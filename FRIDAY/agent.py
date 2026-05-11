"""
friday/agent.py — FridayAgent: top-level interface used by jarvis.py.

This is the only class jarvis.py needs to import.  It mirrors the
VisionAgent interface so the integration pattern is identical:

    # jarvis.py  (Layer -0, right after the VISION block)
    if any(cmd_lower.startswith(p) for p in _FRIDAY_PREFIXES):
        task = command[len("friday "):].strip()
        if self._friday_agent is None:
            self._friday_agent = FridayAgent()
            await self._friday_agent.start()          # or start_sync()
        await self._friday_agent.run_task(task)       # or run_task_sync()

Sync wrappers are provided so jarvis.py doesn't need to be async.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

from friday.command_router import CommandRouter
from friday.config import Config
from friday.websocket_server import FridayServer

log = logging.getLogger("friday.agent")


# ── TTS / speak helpers (delegate to JARVIS, same as vision/agent.py) ─────────

def _jarvis_speak(text: str, blocking: bool = True) -> None:
    try:
        import jarvis as _j
        if blocking:
            _j.speak(text)
        else:
            threading.Thread(target=_j.speak, args=(text,), daemon=True).start()
    except Exception:
        print(f"[FRIDAY] {text}")


# ── Agent ─────────────────────────────────────────────────────────────────────

class FridayAgent:
    """
    FRIDAY mobile execution agent.

    Lifecycle
    ─────────
        agent = FridayAgent()
        agent.start_sync()          # called once on first "friday" command
        agent.run_task_sync(text)   # called for every subsequent command
        agent.stop_sync()           # called on JARVIS shutdown (optional)

    The agent owns a FridayServer instance and a CommandRouter.
    It translates natural-language commands into structured phone actions
    and dispatches them over WebSocket to the connected Android device.
    """

    def __init__(self) -> None:
        self.server  = FridayServer()
        self.router  = CommandRouter()
        self._loop:  asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._started = False

        # Register event hooks
        self.server.on_device_connect(self._on_device_connect)
        self.server.on_device_disconnect(self._on_device_disconnect)
        self.server.on_result(self._on_result)

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def start_sync(self) -> None:
        """
        Start the FRIDAY WebSocket server in a background event loop.
        Blocks briefly until the server is confirmed online.
        Called from the JARVIS main thread.
        """
        if self._started:
            return

        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target  = self._run_loop,
            name    = "friday-agent-loop",
            daemon  = True,
        )
        self._thread.start()

        # Wait for the loop to be running
        for _ in range(20):
            if self._loop.is_running():
                break
            threading.Event().wait(0.1)

        # Start the server inside that loop
        future = asyncio.run_coroutine_threadsafe(self.server.start(), self._loop)
        future.result(timeout=10)

        self._started = True
        log.info(
            "FRIDAY agent started  ws://0.0.0.0:%d/ws  "
            "Open the FRIDAY app on your phone to connect.",
            Config.PORT,
        )

    def stop_sync(self) -> None:
        if not self._started or self._loop is None:
            return
        future = asyncio.run_coroutine_threadsafe(self.server.stop(), self._loop)
        future.result(timeout=5)
        self._started = False

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    # ── Task execution ────────────────────────────────────────────────────────

    def run_task_sync(self, text: str) -> None:
        """
        Route a stripped FRIDAY command and send it to the phone.
        Blocking — returns after the device ACKs or times out.
        Called from the JARVIS main thread.
        """
        if not self._started:
            _jarvis_speak("FRIDAY is not running, Boss.", blocking=False)
            return

        # Check connectivity first
        if self.server.registry.alive_count == 0:
            _jarvis_speak(
                "No phone connected, Boss. "
                "Make sure the FRIDAY app is open and on the same network.",
                blocking=False,
            )
            return

        # Route the command
        route = self.router.route(text)
        if route is None:
            _jarvis_speak(
                f"I couldn't figure out what to do on your phone for: {text}",
                blocking=False,
            )
            return

        action, params = route
        log.info("Dispatching  action=%s  params=%s", action, params)

        # Send and handle result
        try:
            result = self.server.send_command_threadsafe(action, params)
            self._handle_result(action, params, result)
        except RuntimeError as exc:
            log.error("Command failed: %s", exc)
            _jarvis_speak(f"FRIDAY error: {exc}", blocking=False)

    # ── Result handling ───────────────────────────────────────────────────────

    def _handle_result(
        self,
        action: str,
        params: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        """Translate a RESULT payload into a spoken JARVIS response."""
        status  = result.get("status", "")
        message = result.get("message", "")

        if status == "ok":
            spoken = self._success_phrase(action, params, message)
        elif status == "denied":
            spoken = f"Permission denied on your phone for {action}."
        elif status == "failed":
            spoken = f"FRIDAY couldn't complete {action}. {message}".strip()
        else:
            spoken = message or f"{action} done."

        _jarvis_speak(spoken, blocking=False)

    @staticmethod
    def _success_phrase(action: str, params: dict, device_msg: str) -> str:
        """Generate a natural spoken confirmation for common actions."""
        phrases: dict[str, str] = {
            "flash":        "Flash {state}, Boss.",
            "call":         "Calling {contact} now.",
            "sms":          "Message sent to {contact}.",
            "volume":       "Volume {direction}.",
            "brightness":   "Brightness adjusted.",
            "wifi":         "Wi-Fi {state}.",
            "bluetooth":    "Bluetooth {state}.",
            "hotspot":      "Hotspot {state}.",
            "dnd":          "Do Not Disturb {state}.",
            "screenshot":   "Screenshot taken on your phone.",
            "open_app":     "Opening {name} on your phone.",
            "alarm":        "Alarm set for {time}.",
            "timer":        "Timer started.",
            "battery_status": device_msg or "Battery status sent.",
            "media":        "Media {action}.",
        }
        template = phrases.get(action, device_msg or f"{action} done.")
        try:
            return template.format(**params)
        except KeyError:
            return template

    # ── Event hooks ───────────────────────────────────────────────────────────

    async def _on_device_connect(self, device) -> None:
        log.info("Phone connected: %s (%s)", device.device_name, device.device_id)
        _jarvis_speak(
            f"FRIDAY online. {device.device_name} connected, Boss.",
            blocking=False,
        )

    async def _on_device_disconnect(self, device) -> None:
        log.info("Phone disconnected: %s", device.device_id)
        _jarvis_speak("FRIDAY: phone disconnected, Boss.", blocking=False)

    async def _on_result(self, device_id: str, payload: dict) -> None:
        log.debug("Result hook  device=%s  payload=%s", device_id, payload)

    # ── Status helpers ────────────────────────────────────────────────────────

    @property
    def is_running(self) -> bool:
        return self._started

    @property
    def connected_devices(self) -> int:
        return self.server.registry.alive_count

    def status(self) -> dict[str, Any]:
        return {
            "running":           self.is_running,
            "connected_devices": self.connected_devices,
            "devices":           [d.to_dict() for d in self.server.registry.alive()],
            "server_config":     Config.as_dict(),
        }
