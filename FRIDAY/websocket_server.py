"""
friday/websocket_server.py — Async FastAPI WebSocket server for FRIDAY.

Responsibilities
────────────────
• Accept WebSocket connections from the Android app.
• Authenticate devices via a shared secret token (HELLO handshake).
• Maintain a heartbeat loop (server-initiated PING / client PONG).
• Expose send_command() for the rest of JARVIS to push actions to the phone.
• Fire event hooks on connect / disconnect / result.
• Publish events to the JARVIS event bus.

Lifecycle
─────────
    server = FridayServer()
    await server.start()          # starts FastAPI in a background thread
    ...
    result = await server.send_command("flash", {"state": "on"})
    ...
    await server.stop()

The server runs on a dedicated asyncio event loop inside a daemon thread so
it never blocks the main JARVIS thread.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
import uuid
from typing import Any, Callable, Coroutine

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, status

from friday.config import Config
from friday.device_registry import DeviceRecord, DeviceRegistry
from friday.protocol import (
    Message,
    MessageType,
    ResultStatus,
    make_ping,
    make_reject,
    make_welcome,
    make_command,
    make_error,
)

log = logging.getLogger("friday.server")


# ── Event hook type ───────────────────────────────────────────────────────────

ResultHook = Callable[[str, dict[str, Any]], Coroutine[Any, Any, None]]


# ── Pending command tracker ───────────────────────────────────────────────────

class _PendingCommand:
    """Holds a Future that resolves when the device sends a RESULT message."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.future: asyncio.Future = loop.create_future()
        self.created_at: float = time.time()


# ── Server ────────────────────────────────────────────────────────────────────

class FridayServer:
    """
    Async FastAPI WebSocket server.

    All public methods are coroutines and must be awaited from the server's
    own event loop.  Use the thread-safe helpers (send_command_threadsafe)
    when calling from the JARVIS main thread.
    """

    def __init__(self) -> None:
        self.registry   = DeviceRegistry()
        self._app       = self._build_app()
        self._loop:     asyncio.AbstractEventLoop | None = None
        self._thread:   threading.Thread | None = None
        self._server:   uvicorn.Server | None = None
        self._running   = False

        # command_id → _PendingCommand
        self._pending: dict[str, _PendingCommand] = {}
        self._pending_lock = threading.Lock()

        # result hooks — called when a RESULT message arrives
        self._result_hooks: list[ResultHook] = []

    # ── App construction ──────────────────────────────────────────────────────

    def _build_app(self) -> FastAPI:
        app = FastAPI(title="FRIDAY WebSocket Server", version="1.0.0")

        @app.get("/health")
        async def health():
            return {
                "status":       "ok",
                "devices":      self.registry.count,
                "alive_devices": self.registry.alive_count,
            }

        @app.get("/devices")
        async def devices():
            return {"devices": [d.to_dict() for d in self.registry.all()]}

        @app.websocket("/ws")
        async def websocket_endpoint(ws: WebSocket):
            await self._handle_connection(ws)

        return app

    # ── Connection handler ────────────────────────────────────────────────────

    async def _handle_connection(self, ws: WebSocket) -> None:
        """Full lifecycle for one WebSocket connection."""
        await ws.accept()
        log.info("WebSocket accepted  remote=%s", ws.client)

        device: DeviceRecord | None = None

        try:
            # ── Step 1: HELLO handshake (must arrive within CONNECT_TIMEOUT) ──
            device = await asyncio.wait_for(
                self._handshake(ws),
                timeout=Config.CONNECT_TIMEOUT,
            )
            if device is None:
                return   # reject already sent inside _handshake

            # ── Step 2: Register device ───────────────────────────────────────
            device._ws = ws
            await self.registry.register(device)
            self._publish_event("FridayDeviceConnected", device.to_dict())

            # ── Step 3: Concurrent message loop + heartbeat ───────────────────
            await asyncio.gather(
                self._message_loop(ws, device),
                self._heartbeat_loop(ws, device),
            )

        except asyncio.TimeoutError:
            log.warning("Handshake timed out  remote=%s", ws.client)
            await self._send(ws, make_reject("Handshake timeout"))

        except WebSocketDisconnect as exc:
            log.info("WebSocket disconnected  code=%s  device=%s",
                     exc.code, device.device_id if device else "unknown")

        except Exception as exc:
            log.exception("Unexpected error in connection handler: %s", exc)

        finally:
            if device:
                await self.registry.unregister(device.device_id)
                self._publish_event("FridayDeviceDisconnected", {"device_id": device.device_id})
                # Fail any pending commands for this device
                self._fail_pending_for_device(device.device_id)

    # ── Handshake ─────────────────────────────────────────────────────────────

    async def _handshake(self, ws: WebSocket) -> DeviceRecord | None:
        """
        Wait for a HELLO message, validate the token, send WELCOME or REJECT.
        Returns a DeviceRecord on success, None on failure.
        """
        raw = await ws.receive_text()
        try:
            msg = Message.from_dict(json.loads(raw))
        except Exception:
            await self._send(ws, make_reject("Malformed HELLO message"))
            return None

        if msg.type != MessageType.HELLO:
            await self._send(ws, make_reject(f"Expected HELLO, got {msg.type}"))
            return None

        token = msg.payload.get("token", "")
        if token != Config.SECRET_TOKEN:
            log.warning("Auth failed  remote=%s  token=%r", ws.client, token[:8] + "…")
            await self._send(ws, make_reject("Invalid token"))
            return None

        device = DeviceRecord(
            device_id   = msg.payload.get("device_id",   str(uuid.uuid4())),
            device_name = msg.payload.get("device_name", "Unknown Device"),
            platform    = msg.payload.get("platform",    "android"),
            app_version = msg.payload.get("app_version", "0.0.0"),
            metadata    = msg.payload.get("metadata",    {}),
        )

        await self._send(
            ws,
            make_welcome(Config.RECONNECT_DELAY, Config.HEARTBEAT_INTERVAL),
        )
        log.info(
            "Handshake OK  device_id=%s  name=%s  version=%s",
            device.device_id, device.device_name, device.app_version,
        )
        return device

    # ── Message loop ──────────────────────────────────────────────────────────

    async def _message_loop(self, ws: WebSocket, device: DeviceRecord) -> None:
        """Receive and dispatch inbound messages from the device."""
        async for raw in ws.iter_text():
            device.touch()
            try:
                msg = Message.from_dict(json.loads(raw))
            except Exception as exc:
                log.warning("Bad JSON from %s: %s", device.device_id, exc)
                await self._send(ws, make_error("Malformed message"))
                continue

            await self._dispatch(msg, device)

    async def _dispatch(self, msg: Message, device: DeviceRecord) -> None:
        """Route an inbound message to the correct handler."""
        handlers = {
            MessageType.PONG:        self._on_pong,
            MessageType.ACK:         self._on_ack,
            MessageType.RESULT:      self._on_result,
            MessageType.DEVICE_INFO: self._on_device_info,
            MessageType.STATUS:      self._on_status,
            MessageType.ERROR:       self._on_error,
        }
        handler = handlers.get(msg.type)
        if handler:
            await handler(msg, device)
        else:
            log.debug("Unhandled message type %s from %s", msg.type, device.device_id)

    # ── Inbound message handlers ──────────────────────────────────────────────

    async def _on_pong(self, msg: Message, device: DeviceRecord) -> None:
        device.last_ping_at = time.time()
        log.debug("PONG  device=%s  latency=%.0fms",
                  device.device_id,
                  (time.time() - msg.timestamp) * 1000)

    async def _on_ack(self, msg: Message, device: DeviceRecord) -> None:
        ref_id = msg.payload.get("ref_id")
        log.debug("ACK  device=%s  ref_id=%s", device.device_id, ref_id)

    async def _on_result(self, msg: Message, device: DeviceRecord) -> None:
        """Resolve the pending Future for the command that just completed."""
        ref_id = msg.payload.get("ref_id")
        log.info(
            "RESULT  device=%s  ref_id=%s  status=%s",
            device.device_id, ref_id, msg.payload.get("status"),
        )

        # Resolve pending future
        with self._pending_lock:
            pending = self._pending.pop(ref_id, None)
        if pending and not pending.future.done():
            pending.future.set_result(msg.payload)

        # Fire result hooks
        for hook in self._result_hooks:
            try:
                await hook(device.device_id, msg.payload)
            except Exception as exc:
                log.warning("Result hook raised: %s", exc)

        self._publish_event("FridayCommandResult", {
            "device_id": device.device_id,
            **msg.payload,
        })

    async def _on_device_info(self, msg: Message, device: DeviceRecord) -> None:
        device.metadata.update(msg.payload)
        log.info("Device info updated  device=%s  info=%s", device.device_id, msg.payload)

    async def _on_status(self, msg: Message, device: DeviceRecord) -> None:
        log.info("Device status  device=%s  status=%s", device.device_id, msg.payload)
        self._publish_event("FridayDeviceStatus", {
            "device_id": device.device_id,
            **msg.payload,
        })

    async def _on_error(self, msg: Message, device: DeviceRecord) -> None:
        log.warning("Error from device=%s: %s", device.device_id, msg.payload)

    # ── Heartbeat loop ────────────────────────────────────────────────────────

    async def _heartbeat_loop(self, ws: WebSocket, device: DeviceRecord) -> None:
        """Send periodic PINGs; disconnect if the device stops responding."""
        while True:
            await asyncio.sleep(Config.HEARTBEAT_INTERVAL)

            if not device.is_alive:
                log.warning(
                    "Heartbeat timeout  device=%s  last_seen=%.1fs ago",
                    device.device_id,
                    time.time() - device.last_seen,
                )
                await ws.close(code=1001, reason="Heartbeat timeout")
                return

            try:
                await self._send(ws, make_ping())
                log.debug("PING sent  device=%s", device.device_id)
            except Exception:
                return   # connection already dead; _handle_connection will clean up

    # ── Send helper ───────────────────────────────────────────────────────────

    @staticmethod
    async def _send(ws: WebSocket, msg: Message) -> None:
        await ws.send_text(json.dumps(msg.to_dict()))

    # ── Public: send a command ────────────────────────────────────────────────

    async def send_command(
        self,
        action:    str,
        params:    dict[str, Any] | None = None,
        device_id: str | None = None,
        timeout:   float | None = None,
    ) -> dict[str, Any]:
        """
        Send a command to a connected device and await its RESULT.

        Args:
            action:    Action name (e.g. "flash", "call").
            params:    Action parameters dict.
            device_id: Target device ID.  If None, uses the first alive device.
            timeout:   Seconds to wait for RESULT.  Defaults to Config.COMMAND_TIMEOUT.

        Returns:
            The RESULT payload dict from the device.

        Raises:
            RuntimeError: No device connected, or command timed out.
        """
        params  = params  or {}
        timeout = timeout or Config.COMMAND_TIMEOUT

        # Resolve target device
        device = (
            self.registry.get(device_id)
            if device_id
            else next(iter(self.registry.alive()), None)
        )
        if device is None:
            raise RuntimeError("No FRIDAY device connected.")

        # Build message
        cmd_id = str(uuid.uuid4())
        msg    = make_command(action, params, command_id=cmd_id)

        # Register pending future BEFORE sending (avoid race)
        pending = _PendingCommand(self._loop)
        with self._pending_lock:
            self._pending[cmd_id] = pending

        # Send
        try:
            await self._send(device._ws, msg)
            log.info(
                "Command sent  action=%s  params=%s  device=%s  id=%s",
                action, params, device.device_id, cmd_id,
            )
            self._publish_event("FridayCommandSent", {
                "action":    action,
                "params":    params,
                "device_id": device.device_id,
                "cmd_id":    cmd_id,
            })
        except Exception as exc:
            with self._pending_lock:
                self._pending.pop(cmd_id, None)
            raise RuntimeError(f"Failed to send command: {exc}") from exc

        # Await result
        try:
            result = await asyncio.wait_for(pending.future, timeout=timeout)
            return result
        except asyncio.TimeoutError:
            with self._pending_lock:
                self._pending.pop(cmd_id, None)
            raise RuntimeError(
                f"Command '{action}' timed out after {timeout}s "
                f"(device={device.device_id})"
            )

    def send_command_threadsafe(
        self,
        action:    str,
        params:    dict[str, Any] | None = None,
        device_id: str | None = None,
        timeout:   float | None = None,
    ) -> dict[str, Any]:
        """
        Thread-safe wrapper around send_command().

        Call this from the JARVIS main thread (synchronous context).
        Blocks until the device responds or the timeout expires.
        """
        if self._loop is None or not self._running:
            raise RuntimeError("FRIDAY server is not running.")
        future = asyncio.run_coroutine_threadsafe(
            self.send_command(action, params, device_id, timeout),
            self._loop,
        )
        return future.result(timeout=(timeout or Config.COMMAND_TIMEOUT) + 2)

    # ── Hook registration ─────────────────────────────────────────────────────

    def on_result(self, hook: ResultHook) -> None:
        """Register a coroutine called whenever a RESULT message arrives."""
        self._result_hooks.append(hook)

    def on_device_connect(self, hook) -> None:
        self.registry.on_connect(hook)

    def on_device_disconnect(self, hook) -> None:
        self.registry.on_disconnect(hook)

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    async def start(self) -> None:
        """Start the uvicorn server in a background daemon thread."""
        if self._running:
            log.warning("FRIDAY server already running.")
            return

        Config.validate()
        log.info("Starting FRIDAY WebSocket server  %s", Config.as_dict())

        self._loop = asyncio.get_event_loop()

        cfg = uvicorn.Config(
            app       = self._app,
            host      = Config.HOST,
            port      = Config.PORT,
            log_level = "warning",   # uvicorn's own logs — keep quiet
            ws_ping_interval = None, # we manage heartbeats ourselves
            ws_ping_timeout  = None,
        )
        self._server = uvicorn.Server(cfg)

        self._thread = threading.Thread(
            target  = self._run_server,
            name    = "friday-server",
            daemon  = True,
        )
        self._thread.start()
        self._running = True

        # Give uvicorn a moment to bind the port
        await asyncio.sleep(0.5)
        log.info(
            "FRIDAY server online  ws://localhost:%d/ws  "
            "health: http://localhost:%d/health",
            Config.PORT, Config.PORT,
        )

    def _run_server(self) -> None:
        """Entry point for the server thread — runs its own event loop."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        loop.run_until_complete(self._server.serve())

    async def stop(self) -> None:
        """Gracefully shut down the server."""
        if not self._running:
            return
        log.info("Stopping FRIDAY server…")
        if self._server:
            self._server.should_exit = True
        self._running = False
        log.info("FRIDAY server stopped.")

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _fail_pending_for_device(self, device_id: str) -> None:
        """Fail all pending commands when a device disconnects."""
        with self._pending_lock:
            to_fail = {
                cid: p for cid, p in self._pending.items()
                # We don't track which device owns which command, so fail all
                # (safe: only one device is typically connected)
            }
            self._pending.clear()
        for cid, pending in to_fail.items():
            if not pending.future.done():
                pending.future.set_exception(
                    RuntimeError(f"Device {device_id} disconnected before result.")
                )

    @staticmethod
    def _publish_event(event_type: str, payload: dict) -> None:
        """Publish to the JARVIS event bus (best-effort — never raises)."""
        try:
            from core.event_bus import bus, EventPriority
            from core.event_bus import Event
            bus.publish(Event(
                event_type   = event_type,
                payload      = payload,
                source_agent = "friday",
                priority     = EventPriority.MEDIUM,
            ))
        except Exception:
            pass   # event bus unavailable (e.g. standalone testing)
