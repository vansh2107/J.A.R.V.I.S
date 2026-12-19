"""
FRIDAY/friday_core/websocket_server.py
────────────────────────────────────────
Async FastAPI WebSocket server for the FRIDAY mobile subsystem.

Responsibilities
────────────────
• Accept WebSocket connections from the Android FRIDAY app
• Authenticate devices via shared secret token (HELLO handshake)
• Maintain heartbeat loop (server PING → client PONG)
• Expose send_command() for JARVIS to push actions to the phone
• Fire event hooks on connect / disconnect / result
• Publish events to the JARVIS event bus
• Log startup / connection banners; important user-facing lines also use jarvis_say (TTS)

Endpoint
────────
  WebSocket : ws://<host>:<port>/ws
  Health    : http://<host>:<port>/health
  Devices   : http://<host>:<port>/devices
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import socket
import threading
import time
import uuid
from typing import Any, Callable, Coroutine

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from friday_core.config import Config
from friday_core.device_registry import DeviceRecord, DeviceRegistry
from friday_core.protocol import (
    Message,
    MessageType,
    make_command,
    make_error,
    make_ping,
    make_reject,
    make_welcome,
)
from friday_core.telemetry_store import telemetry_store
from friday_core.notification_store import notification_store
from friday_core.friday_voice import friday_jarvis_say

log = logging.getLogger("friday.server")

# ── FRIDAY console + voice ────────────────────────────────────────────────────
# Technical lines go to the logger. User-facing phrases use jarvis.jarvis_say
# (same as the rest of JARVIS: coloured terminal line + TTS).


def _banner(
    text: str,
    *,
    speak: str | None = None,
    decorative: bool = False,
) -> None:
    """
    Log a FRIDAY line; optionally speak a short phrase via jarvis_say.

    Args:
        text: Full technical line for logs (may include timestamps in message body).
        speak: If set, passed to jarvis_say (plain language). If None, nothing is spoken.
        decorative: Separator / ASCII art — log at DEBUG only, never spoken.
    """
    ts = time.strftime("%H:%M:%S")
    if decorative:
        log.debug("[%s] [FRIDAY] %s", ts, text)
        return
    log.info("[%s] [FRIDAY] %s", ts, text)
    if speak:
        friday_jarvis_say(speak, blocking=False)


# ── Local IP helper ───────────────────────────────────────────────────────────

def _local_ip() -> str:
    """Return the machine's LAN IP (the one reachable from the phone)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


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

    The server runs on a dedicated asyncio event loop inside a daemon thread
    so it never blocks the JARVIS main thread.

    Call send_command_threadsafe() from the JARVIS main thread.
    """

    def __init__(self) -> None:
        self.registry    = DeviceRegistry()
        self._app        = self._build_app()
        self._srv_loop:  asyncio.AbstractEventLoop | None = None   # server's own loop
        self._thread:    threading.Thread | None = None
        self._server:    uvicorn.Server | None = None
        self._running    = False
        self._bind_event = threading.Event()   # set when uvicorn is confirmed bound

        self._pending:      dict[str, _PendingCommand] = {}
        self._pending_lock  = threading.Lock()
        self._result_hooks: list[ResultHook] = []

    # ── FastAPI app ───────────────────────────────────────────────────────────

    def _build_app(self) -> FastAPI:
        app = FastAPI(title="FRIDAY WebSocket Server", version="1.0.0")

        @app.on_event("startup")
        async def _on_startup():
            """Called by uvicorn once the server is fully bound and listening."""
            ip   = _local_ip()
            port = Config.PORT
            for sep in ("━" * 52,):
                _banner(sep, decorative=True)
            _banner("FRIDAY WebSocket server ONLINE", decorative=True)
            _banner(f"  Endpoint  : ws://{ip}:{port}/ws", decorative=True)
            _banner(f"  Health    : http://{ip}:{port}/health", decorative=True)
            _banner(f"  Binding   : {Config.HOST}:{port}  (all interfaces)", decorative=True)
            _banner(f"  Token     : {Config.SECRET_TOKEN[:4]}{'*' * (len(Config.SECRET_TOKEN)-4)}", decorative=True)
            for sep in ("━" * 52,):
                _banner(sep, decorative=True)
            _banner("Waiting for FRIDAY app to connect…", decorative=True)
            _banner(f"  → Open the FRIDAY app on your phone", decorative=True)
            _banner(f"  → Make sure phone is on the same Wi-Fi as this PC", decorative=True)
            _banner(f"  → Set server IP to {ip} in the app", decorative=True)
            for sep in ("━" * 52,):
                _banner(sep, decorative=True)
            self._bind_event.set()   # unblock start()

        @app.get("/health")
        async def health():
            return {
                "status":        "ok",
                "server":        "FRIDAY/1.0",
                "host":          Config.HOST,
                "port":          Config.PORT,
                "devices":       self.registry.count,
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
        remote = f"{ws.client.host}:{ws.client.port}" if ws.client else "unknown"
        await ws.accept()
        _banner(f"New connection from {remote}")

        device: DeviceRecord | None = None

        try:
            # Step 1: HELLO handshake
            device = await asyncio.wait_for(
                self._handshake(ws, remote),
                timeout=Config.CONNECT_TIMEOUT,
            )
            if device is None:
                _banner(
                    f"Connection rejected  remote={remote}",
                    speak="FRIDAY rejected that connection.",
                )
                return

            # Step 2: Register
            device._ws = ws
            await self.registry.register(device)
            self._publish_event("FridayDeviceConnected", device.to_dict())

            for sep in ("━" * 52,):
                _banner(sep, decorative=True)
            _banner(f"PHONE CONNECTED")
            _banner(f"  Name     : {device.device_name}")
            _banner(f"  ID       : {device.device_id}")
            _banner(f"  Platform : {device.platform}")
            _banner(f"  Version  : {device.app_version}")
            _banner(f"  Remote   : {remote}")
            _banner(f"  Total    : {self.registry.alive_count} device(s) online")
            for sep in ("━" * 52,):
                _banner(sep, decorative=True)

            # Step 3: Message loop + heartbeat (run concurrently)
            await asyncio.gather(
                self._message_loop(ws, device),
                self._heartbeat_loop(ws, device),
            )

        except asyncio.TimeoutError:
            _banner(
                f"Handshake timed out  remote={remote}",
                speak="FRIDAY handshake timed out. Check Wi-Fi and the app.",
            )
            try:
                await self._send(ws, make_reject("Handshake timeout"))
            except Exception:
                pass

        except WebSocketDisconnect as exc:
            dn = device.device_name if device else "unknown"
            _banner(
                f"WebSocket disconnected  "
                f"code={exc.code}  "
                f"device={dn}",
            )

        except Exception as exc:
            _banner(
                f"ERROR in connection handler  remote={remote}  error={exc}",
                speak="FRIDAY connection error. Check the log for details.",
            )
            log.exception("Unexpected error in connection handler: %s", exc)

        finally:
            if device:
                await self.registry.unregister(device.device_id)
                self._publish_event(
                    "FridayDeviceDisconnected",
                    {"device_id": device.device_id},
                )
                self._fail_pending_for_device(device.device_id)
                telemetry_store.clear(device.device_id)
                notification_store.clear(device.device_id)
                for sep in ("━" * 52,):
                    _banner(sep, decorative=True)
                _banner(f"PHONE DISCONNECTED")
                _banner(f"  Name   : {device.device_name}")
                _banner(f"  ID     : {device.device_id}")
                _banner(f"  Total  : {self.registry.alive_count} device(s) online")
                for sep in ("━" * 52,):
                    _banner(sep, decorative=True)

    # ── Auth throttling ───────────────────────────────────────────────────────
    # Simple in-memory throttle: too many failed handshakes from one IP gets
    # it rejected for a cooldown window (brute-force protection for the token).
    _auth_failures: dict = {}   # ip -> [fail_count, first_fail_ts, blocked_until]
    _AUTH_MAX_FAILURES = 5
    _AUTH_BLOCK_SECONDS = 300.0
    _AUTH_WINDOW_SECONDS = 600.0

    def _auth_blocked(self, ip: str) -> bool:
        entry = self._auth_failures.get(ip)
        if not entry:
            return False
        if entry[2] and time.time() < entry[2]:
            return True
        if entry[2] or time.time() - entry[1] > self._AUTH_WINDOW_SECONDS:
            # Window expired — reset
            del self._auth_failures[ip]
        return False

    def _record_auth_failure(self, ip: str) -> None:
        now = time.time()
        entry = self._auth_failures.get(ip)
        if not entry or now - entry[1] > self._AUTH_WINDOW_SECONDS:
            entry = [0, now, 0.0]
            self._auth_failures[ip] = entry
        entry[0] += 1
        if entry[0] >= self._AUTH_MAX_FAILURES:
            entry[2] = now + self._AUTH_BLOCK_SECONDS
            log.warning("Auth throttling: blocking remote IP %s for %ds",
                        ip, int(self._AUTH_BLOCK_SECONDS))

    # ── Handshake ─────────────────────────────────────────────────────────────

    async def _handshake(self, ws: WebSocket, remote: str) -> DeviceRecord | None:
        client_ip = ws.client.host if ws.client else remote
        """
        Await HELLO, validate token, send WELCOME or REJECT.
        Returns DeviceRecord on success, None on failure.
        """
        try:
            raw = await ws.receive_text()
        except Exception as exc:
            _banner(
                f"Failed to receive HELLO  remote={remote}  error={exc}",
                speak="FRIDAY did not receive a valid hello from the phone.",
            )
            return None

        try:
            msg = Message.from_dict(json.loads(raw))
        except Exception as exc:
            _banner(
                f"Malformed HELLO JSON  remote={remote}  error={exc}",
                speak="FRIDAY received a bad hello message from the phone.",
            )
            await self._send(ws, make_reject("Malformed HELLO message"))
            return None

        if msg.type != MessageType.HELLO:
            _banner(
                f"Expected HELLO, got {msg.type}  remote={remote}",
                speak="FRIDAY expected a hello handshake first.",
            )
            await self._send(ws, make_reject(f"Expected HELLO, got {msg.type}"))
            return None

        if self._auth_blocked(client_ip):
            log.warning("Auth rejected (throttled)  remote=%s", remote)
            await self._send(ws, make_reject("Too many failed attempts. Try again later."))
            return None

        token = str(msg.payload.get("token", ""))
        if not hmac.compare_digest(token, Config.SECRET_TOKEN):
            self._record_auth_failure(client_ip)
            _banner(
                f"AUTH FAILED  remote={remote}  (wrong token)",
                speak="FRIDAY security token mismatch. Update the token on your phone.",
            )
            log.warning("Auth failed  remote=%s", remote)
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
        _banner(f"Handshake OK  device={device.device_name}  id={device.device_id[:8]}")
        return device

    # ── Message loop ──────────────────────────────────────────────────────────

    async def _message_loop(self, ws: WebSocket, device: DeviceRecord) -> None:
        """Receive and dispatch inbound messages from the device."""
        async for raw in ws.iter_text():
            device.touch()
            try:
                msg = Message.from_dict(json.loads(raw))
            except Exception as exc:
                _banner(
                    f"Bad JSON from {device.device_name}: {exc}",
                    speak="FRIDAY received invalid JSON from your phone.",
                )
                await self._send(ws, make_error("Malformed message"))
                continue
            await self._dispatch(msg, device)

    async def _dispatch(self, msg: Message, device: DeviceRecord) -> None:
        handlers = {
            MessageType.PONG:         self._on_pong,
            MessageType.ACK:          self._on_ack,
            MessageType.RESULT:       self._on_result,
            MessageType.DEVICE_INFO:  self._on_device_info,
            MessageType.STATUS:       self._on_status,
            MessageType.NOTIFICATION: self._on_notification,
            MessageType.ERROR:        self._on_error,
        }
        handler = handlers.get(msg.type)
        if handler:
            await handler(msg, device)
        else:
            log.debug("Unhandled type %s from %s", msg.type, device.device_id)

    # ── Inbound handlers ──────────────────────────────────────────────────────

    async def _on_pong(self, msg: Message, device: DeviceRecord) -> None:
        latency_ms = (time.time() - msg.timestamp) * 1000
        device.last_ping_at = time.time()
        log.debug("PONG  device=%s  latency=%.0fms", device.device_name, latency_ms)

    async def _on_ack(self, msg: Message, device: DeviceRecord) -> None:
        ref_id = msg.payload.get("ref_id", "")
        log.debug("ACK  device=%s  ref=%s", device.device_name, ref_id[:8])

    async def _on_result(self, msg: Message, device: DeviceRecord) -> None:
        ref_id = msg.payload.get("ref_id", "")
        status = msg.payload.get("status", "?")
        log.info(
            "RESULT  device=%s  ref=%s  status=%s",
            device.device_name,
            ref_id[:8],
            status,
        )

        with self._pending_lock:
            pending = self._pending.pop(ref_id, None)
        if pending and not pending.future.done():
            pending.future.set_result(msg.payload)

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
        _banner(
            f"Device info updated  device={device.device_name}  info={msg.payload}",
            speak="FRIDAY updated device information from your phone.",
        )

    async def _on_status(self, msg: Message, device: DeviceRecord) -> None:
        payload = msg.payload
        # Store in telemetry cache
        snap = telemetry_store.update(device.device_id, {
            **payload,
            "device_name": device.device_name,
            "platform":    device.platform,
            "app_version": device.app_version,
        })
        if Config.TELEMETRY_BANNER:
            _banner(
                f"TELEMETRY  device={device.device_name}  "
                f"battery={snap.battery_pct}%  "
                f"charging={snap.is_charging}  "
                f"wifi={snap.wifi_ssid or 'off'}"
            )
        else:
            log.debug(
                "TELEMETRY  device=%s  battery=%d%%  charging=%s  wifi=%s",
                device.device_name,
                snap.battery_pct,
                snap.is_charging,
                snap.wifi_ssid or "off",
            )
        self._publish_event("FridayDeviceStatus", {
            "device_id": device.device_id,
            **payload,
        })

    async def _on_error(self, msg: Message, device: DeviceRecord) -> None:
        _banner(
            f"ERROR from device={device.device_name}  payload={msg.payload}",
            speak="FRIDAY error reported from your phone.",
        )

    async def _on_notification(self, msg: Message, device: DeviceRecord) -> None:
        """Store inbound notification and publish to event bus."""
        from core.ecosystem_events import Topics

        payload = msg.payload
        record  = notification_store.add(device.device_id, payload)
        title_snip = (record.title or "")[:80].replace('"', "").strip()
        _banner(
            f"NOTIFICATION  device={device.device_name}  "
            f"app={record.app_name}  "
            f"title=\"{record.title[:50]}\"",
            speak=(
                f"FRIDAY notification from {record.app_name}. "
                f"{title_snip or 'No title.'}"
            ),
        )
        self._publish_event(
            Topics.NOTIFICATION_RECEIVED,
            {
            "device_id": device.device_id,
            **payload,
        },
        )

    # ── Heartbeat ─────────────────────────────────────────────────────────────

    async def _heartbeat_loop(self, ws: WebSocket, device: DeviceRecord) -> None:
        while True:
            await asyncio.sleep(Config.HEARTBEAT_INTERVAL)
            if not device.is_alive:
                _banner(
                    f"Heartbeat timeout  device={device.device_name}  "
                    f"last_seen={time.time() - device.last_seen:.1f}s ago",
                    speak="FRIDAY lost heartbeat from your phone. Connection will close.",
                )
                try:
                    await ws.close(code=1001, reason="Heartbeat timeout")
                except Exception:
                    pass
                return
            try:
                await self._send(ws, make_ping())
                log.debug("PING  device=%s", device.device_name)
            except Exception:
                return

    # ── Send ──────────────────────────────────────────────────────────────────

    @staticmethod
    async def _send(ws: WebSocket, msg: Message) -> None:
        await ws.send_text(json.dumps(msg.to_dict()))

    # ── Public: send command ──────────────────────────────────────────────────

    async def send_command(
        self,
        action:    str,
        params:    dict[str, Any] | None = None,
        device_id: str | None = None,
        timeout:   float | None = None,
    ) -> dict[str, Any]:
        params  = params  or {}
        timeout = timeout or Config.COMMAND_TIMEOUT

        device = (
            self.registry.get(device_id)
            if device_id
            else next(iter(self.registry.alive()), None)
        )
        if device is None:
            raise RuntimeError("No FRIDAY device connected.")

        cmd_id  = str(uuid.uuid4())
        msg     = make_command(action, params, command_id=cmd_id)
        pending = _PendingCommand(self._srv_loop)

        with self._pending_lock:
            self._pending[cmd_id] = pending

        try:
            await self._send(device._ws, msg)
            _banner(
                f"COMMAND sent  action={action}  "
                f"device={device.device_name}  id={cmd_id[:8]}",
                speak=(
                    f"FRIDAY sending {action.replace('_', ' ')} "
                    f"to {device.device_name}."
                ),
            )
            self._publish_event("FridayCommandSent", {
                "action": action, "params": params,
                "device_id": device.device_id, "cmd_id": cmd_id,
            })
        except Exception as exc:
            with self._pending_lock:
                self._pending.pop(cmd_id, None)
            raise RuntimeError(f"Failed to send command: {exc}") from exc

        try:
            return await asyncio.wait_for(pending.future, timeout=timeout)
        except asyncio.TimeoutError:
            with self._pending_lock:
                self._pending.pop(cmd_id, None)
            raise RuntimeError(
                f"Command '{action}' timed out after {timeout}s "
                f"(device={device.device_name})"
            )

    def send_command_threadsafe(
        self,
        action:    str,
        params:    dict[str, Any] | None = None,
        device_id: str | None = None,
        timeout:   float | None = None,
    ) -> dict[str, Any]:
        """Call from the JARVIS main thread (synchronous context)."""
        if self._srv_loop is None or not self._running:
            raise RuntimeError("FRIDAY server is not running.")
        future = asyncio.run_coroutine_threadsafe(
            self.send_command(action, params, device_id, timeout),
            self._srv_loop,
        )
        return future.result(timeout=(timeout or Config.COMMAND_TIMEOUT) + 2)

    # ── Hooks ─────────────────────────────────────────────────────────────────

    def on_result(self, hook: ResultHook) -> None:
        self._result_hooks.append(hook)

    def on_device_connect(self, hook) -> None:
        self.registry.on_connect(hook)

    def on_device_disconnect(self, hook) -> None:
        self.registry.on_disconnect(hook)

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    async def start(self) -> None:
        """
        Start the uvicorn server in a background daemon thread.
        Blocks until the server is confirmed bound and listening.
        """
        if self._running:
            _banner(
                "Server already running — skipping start.",
                speak="FRIDAY server was already running.",
            )
            return

        Config.validate()
        _banner(
            f"Starting FRIDAY WebSocket server on {Config.HOST}:{Config.PORT}…",
            decorative=True
        )

        cfg = uvicorn.Config(
            app              = self._app,
            host             = Config.HOST,   # "0.0.0.0" — all interfaces
            port             = Config.PORT,
            log_level        = "warning",     # suppress uvicorn's own noise
            ws_ping_interval = None,          # we manage heartbeats ourselves
            ws_ping_timeout  = None,
        )
        self._server = uvicorn.Server(cfg)
        self._bind_event.clear()

        self._thread = threading.Thread(
            target = self._run_server_thread,
            name   = "friday-server",
            daemon = True,
        )
        self._thread.start()
        self._running = True

        # Block until the startup event fires (uvicorn confirmed bound)
        # or timeout after 8 seconds
        bound = self._bind_event.wait(timeout=8.0)
        if not bound:
            _banner(
                "WARNING: Server may not have bound to port — startup event not received",
                speak="FRIDAY warning: server may not have bound to the port.",
            )
        else:
            _banner(
                f"Server confirmed listening on port {Config.PORT}",
                decorative=True
            )

    def _run_server_thread(self) -> None:
        """Runs in a daemon thread — owns its own event loop."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._srv_loop = loop   # store reference for send_command_threadsafe
        try:
            loop.run_until_complete(self._server.serve())
        except Exception as exc:
            _banner(
                f"Server thread crashed: {exc}",
                speak="FRIDAY server thread crashed. Check the log.",
            )
            log.exception("Server thread crashed: %s", exc)

    async def stop(self) -> None:
        if not self._running:
            return
        _banner("Stopping FRIDAY server…", speak="FRIDAY phone link server is stopping.")
        if self._server:
            self._server.should_exit = True
        self._running = False
        _banner("FRIDAY server stopped.", speak="FRIDAY server stopped.")

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _fail_pending_for_device(self, device_id: str) -> None:
        with self._pending_lock:
            to_fail = dict(self._pending)
            self._pending.clear()
        for cid, pending in to_fail.items():
            if not pending.future.done():
                pending.future.set_exception(
                    RuntimeError(f"Device {device_id} disconnected before result.")
                )

    @staticmethod
    def _publish_event(event_type: str, payload: dict) -> None:
        try:
            from event_bus import Event, EventPriority, bus
            from core.ecosystem_events import Subsystem

            bus.publish(
                Event(
                    event_type=event_type,
                    payload=payload,
                    source_agent="friday",
                    priority=EventPriority.MEDIUM,
                    subsystem=Subsystem.FRIDAY.value,
                )
            )
        except Exception:
            pass
