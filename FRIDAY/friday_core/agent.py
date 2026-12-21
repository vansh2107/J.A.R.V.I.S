"""
FRIDAY/friday_core/agent.py
────────────────────────────
FridayAgent — top-level interface used by jarvis.py.

This is the only class jarvis.py needs to import.  It mirrors the
VisionAgent interface so the integration pattern is identical:

    # jarvis.py  (Layer -0B, right after the VISION block)
    if any(cmd_lower.startswith(p) for p in _FRIDAY_PREFIXES):
        task = command[len("friday "):].strip()
        if self._friday_agent is None:
            self._friday_agent = FridayAgent()
            self._friday_agent.start_sync()
        self._friday_agent.run_task_sync(task)

Firewall guarantee
──────────────────
run_task_sync() NEVER returns control to the JARVIS desktop pipeline.
Even when a command is unrecognised, FRIDAY speaks the error and returns.
Desktop execution is structurally impossible for any "friday ..." command.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any

from friday_core.command_router import CommandRouter, ParsedCommand
from friday_core.config import Config
from friday_core.friday_voice import friday_jarvis_say, set_output_sink
from friday_core.websocket_server import FridayServer
from friday_core.telemetry_store import telemetry_store

log = logging.getLogger("friday.agent")


# ── TTS bridge (jarvis_say = coloured line + TTS, same as rest of JARVIS) ─────

def _jarvis_speak(text: str, blocking: bool = True) -> None:
    friday_jarvis_say(text, blocking=blocking)


# ── Agent ─────────────────────────────────────────────────────────────────────

class FridayAgent:
    """
    FRIDAY mobile execution agent.

    Lifecycle
    ─────────
        agent = FridayAgent()
        agent.start_sync()           # called once on first "friday" command
        agent.run_task_sync(text)    # called for every subsequent command
        agent.stop_sync()            # called on JARVIS shutdown (optional)
    """

    def __init__(self, output: Any = None) -> None:
        if output is not None:
            set_output_sink(output)
        self.output_sink = output
        self.server  = FridayServer()
        self.router  = CommandRouter()
        self._loop:   asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._started = False

        # Wire server-level event hooks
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
            target = self._run_loop,
            name   = "friday-agent-loop",
            daemon = True,
        )
        self._thread.start()

        # Wait for the loop to actually start running
        deadline = time.time() + 5.0
        while not self._loop.is_running() and time.time() < deadline:
            threading.Event().wait(0.05)

        # Start the WebSocket server inside that loop
        future = asyncio.run_coroutine_threadsafe(self.server.start(), self._loop)
        future.result(timeout=10)

        self._started = True
        log.info(
            "FRIDAY agent started  ws://0.0.0.0:%d/ws  "
            "Open the FRIDAY app on your phone to connect.",
            Config.PORT,
        )

    def stop_sync(self) -> None:
        """Gracefully stop the server. Called on JARVIS shutdown."""
        if not self._started or self._loop is None:
            return
        future = asyncio.run_coroutine_threadsafe(self.server.stop(), self._loop)
        future.result(timeout=5)
        self._started = False
        log.info("FRIDAY agent stopped.")

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    # ── Task execution ────────────────────────────────────────────────────────

    def run_task_sync(self, raw_text: str) -> None:
        """
        Parse raw_text, route it to the phone, speak the result.

        This method is the FIREWALL — it always returns without touching
        any JARVIS desktop logic, regardless of parse outcome.

        Args:
            raw_text: Command text with "friday " prefix already stripped.
        """
        t_start = time.time()
        log.info("FRIDAY task received  text=%r", raw_text)

        # ── Guard: server must be running ─────────────────────────────────────
        if not self._started:
            log.error("FRIDAY task received but agent is not started.")
            _jarvis_speak("FRIDAY is not running, Boss.", blocking=False)
            return

        # ── Guard: phone must be connected ────────────────────────────────────
        if self.server.registry.alive_count == 0:
            log.warning("FRIDAY task received but no device connected.")
            _jarvis_speak(
                "No phone connected, Boss. "
                "Make sure the FRIDAY app is open and on the same Wi-Fi.",
                blocking=False,
            )
            return

        # ── Parse ─────────────────────────────────────────────────────────────
        cmd: ParsedCommand = self.router.route(raw_text)

        if not cmd.routed:
            log.warning(
                "FRIDAY unrecognised command  id=%s  text=%r  "
                "[desktop execution blocked]",
                cmd.parse_id, raw_text,
            )
            _jarvis_speak(
                f"I understood this is a phone command, Boss, "
                f"but I don't know how to handle: {raw_text}",
                blocking=False,
            )
            return

        # ── Dispatch ──────────────────────────────────────────────────────────
        log.info(
            "FRIDAY dispatch  id=%s  action=%s  payload=%s  device_count=%d",
            cmd.parse_id, cmd.action, cmd.payload,
            self.server.registry.alive_count,
        )

        # ── Test command: fire-and-forget, no RESULT wait ──────────────────────
        if cmd.action == "test":
            self._dispatch_test(cmd)
            return

        # ── Battery status: read from telemetry cache, no WebSocket needed ────
        if cmd.action == "battery_status":
            self._dispatch_battery_status(cmd)
            return

        try:
            result = self.server.send_command_threadsafe(cmd.action, cmd.payload)
            elapsed = (time.time() - t_start) * 1000
            log.info(
                "FRIDAY result  id=%s  action=%s  status=%s  elapsed=%.0fms",
                cmd.parse_id, cmd.action,
                result.get("status", "?"), elapsed,
            )
            self._handle_result(cmd, result)

        except RuntimeError as exc:
            log.error(
                "FRIDAY dispatch failed  id=%s  action=%s  error=%s",
                cmd.parse_id, cmd.action, exc,
            )
            _jarvis_speak(f"FRIDAY error: {exc}", blocking=False)

    # ── Battery status ────────────────────────────────────────────────────────

    def _dispatch_battery_status(self, cmd: ParsedCommand) -> None:
        """
        Read battery info from the telemetry cache and speak it.
        No WebSocket round-trip needed — telemetry is pushed periodically.
        """
        log.info("FRIDAY battery status query  id=%s", cmd.parse_id)

        # Try device-specific first, then any connected device
        snap = None
        alive = self.server.registry.alive()
        if alive:
            snap = telemetry_store.get(alive[0].device_id)
        if snap is None:
            snap = telemetry_store.get_any()

        if snap is None:
            _jarvis_speak(
                "No telemetry received yet, Boss. "
                "The FRIDAY app may still be initialising.",
                blocking=False,
            )
            return

        if snap.is_stale:
            _jarvis_speak(
                f"Last known battery was {snap.battery_pct} percent, "
                f"but that data is {int(snap.age_seconds)} seconds old, Boss.",
                blocking=False,
            )
            return

        _jarvis_speak(snap.battery_summary(), blocking=False)
        log.info(
            "FRIDAY battery status  device=%s  pct=%d  charging=%s  age=%.0fs",
            snap.device_name, snap.battery_pct,
            snap.is_charging, snap.age_seconds,
        )

    # ── Test command ──────────────────────────────────────────────────────────

    def _dispatch_test(self, cmd: ParsedCommand) -> None:
        """
        Fire-and-forget connectivity test.
        Sends { action: "test", message: "Hello from JARVIS" } to the phone
        and speaks the result without blocking on a RESULT reply.
        """
        log.info(
            "FRIDAY test command  id=%s  payload=%s",
            cmd.parse_id, cmd.payload,
        )
        try:
            # Use a short timeout — test should be near-instant
            result = self.server.send_command_threadsafe(
                cmd.action, cmd.payload, timeout=8.0
            )
            status = result.get("status", "")
            msg    = result.get("message", "")
            if status == "ok":
                log.info("FRIDAY test SUCCESS  id=%s  device_reply=%r", cmd.parse_id, msg)
                _jarvis_speak(
                    f"FRIDAY connection test passed, Boss. "
                    f"Phone replied: {msg or 'acknowledged'}.",
                    blocking=False,
                )
            else:
                log.warning("FRIDAY test returned non-ok  status=%s  msg=%s", status, msg)
                _jarvis_speak(
                    f"FRIDAY test completed but phone reported: {msg or status}.",
                    blocking=False,
                )
        except RuntimeError as exc:
            log.error("FRIDAY test failed  id=%s  error=%s", cmd.parse_id, exc)
            _jarvis_speak(
                f"FRIDAY connection test failed, Boss. {exc}",
                blocking=False,
            )

    # ── Result → speech ───────────────────────────────────────────────────────

    def _handle_result(self, cmd: ParsedCommand, result: dict[str, Any]) -> None:
        """Translate a device RESULT payload into a spoken JARVIS response."""
        status  = result.get("status", "")
        message = result.get("message", "")

        if status == "ok":
            spoken = self._success_phrase(cmd.action, cmd.payload, message)
        elif status == "denied":
            spoken = (
                f"Permission denied on your phone for {cmd.action.replace('_', ' ')}, Boss. "
                "Please grant the required permission in the FRIDAY app."
            )
        elif status == "failed":
            spoken = (
                f"FRIDAY couldn't complete {cmd.action.replace('_', ' ')}. "
                f"{message}".strip()
            )
        else:
            spoken = message or f"{cmd.action.replace('_', ' ')} done."

        _jarvis_speak(spoken, blocking=False)

    # ── Success phrase map ────────────────────────────────────────────────────

    _PHRASES: dict[str, str] = {
        # flashlight
        "flashlight_on":      "Flashlight on, Boss.",
        "flashlight_off":     "Flashlight off, Boss.",
        "flashlight_toggle":  "Flashlight toggled, Boss.",
        # calls / messages
        "call":               "Calling {contact} now, Boss.",
        "sms":                "Message sent to {contact}, Boss.",
        "whatsapp_contact":   "WhatsApp updated for {contact}, Boss.",
        # volume
        "volume_up":          "Volume up.",
        "volume_down":        "Volume down.",
        "volume_mute":        "Phone muted, Boss.",
        "volume_unmute":      "Phone unmuted, Boss.",
        "volume_set":         "Volume set, Boss.",
        # brightness
        "brightness_set":     "Brightness set to {level} percent.",
        "brightness_up":      "Brightness increased.",
        "brightness_down":    "Brightness decreased.",
        "brightness_auto_on": "Adaptive brightness on, Boss.",
        "brightness_auto_off": "Adaptive brightness off, Boss.",
        "brightness_auto_toggle": "Adaptive brightness toggled, Boss.",
        # connectivity
        "wifi_on":            "Wi-Fi on, Boss.",
        "wifi_off":           "Wi-Fi off, Boss.",
        "wifi_toggle":        "Wi-Fi toggled, Boss.",
        "wifi_status":        "{device_reply}",
        "bluetooth_on":       "Bluetooth on, Boss.",
        "bluetooth_off":      "Bluetooth off, Boss.",
        "bluetooth_toggle":   "Bluetooth toggled, Boss.",
        "bluetooth_status":   "{device_reply}",
        "hotspot_on":         "Hotspot on, Boss.",
        "hotspot_off":        "Hotspot off, Boss.",
        "hotspot_toggle":     "Hotspot toggled, Boss.",
        "hotspot_status":     "{device_reply}",
        # DND
        "dnd_on":             "Do Not Disturb on, Boss.",
        "dnd_off":            "Do Not Disturb off, Boss.",
        "dnd_toggle":         "Do Not Disturb toggled, Boss.",
        # misc
        "screenshot":         "Screenshot taken on your phone, Boss.",
        "open_app":           "Opening {name} on your phone.",
        "alarm_set":          "Alarm set for {time}, Boss.",
        "alarm_cancel":       "{device_reply}",
        "timer_set":          "Timer started, Boss.",
        "battery_status":     "{device_reply}",
        "location_share":     "Location shared with {contact}, Boss.",
        # media
        "media_play":         "Playing.",
        "media_pause":        "Paused.",
        "media_stop":         "Stopped playback.",
        "media_next":         "Next track.",
        "media_previous":     "Previous track.",
        # test
        "test":               "FRIDAY connection test passed, Boss.",
    }

    @classmethod
    def _success_phrase(cls, action: str, payload: dict, device_msg: str) -> str:
        template = cls._PHRASES.get(action)
        if not template:
            return device_msg or f"{action.replace('_', ' ')} done, Boss."
        try:
            # device_msg must not use key "message" — command payloads (e.g. sms) include "message".
            return template.format(device_reply=device_msg, **payload)
        except KeyError:
            return device_msg or template

    # ── Server event hooks ────────────────────────────────────────────────────

    async def _on_device_connect(self, device) -> None:
        log.info(
            "FRIDAY device connected  name=%s  id=%s  platform=%s  version=%s",
            device.device_name, device.device_id,
            device.platform, device.app_version,
        )
        _jarvis_speak(
            f"FRIDAY online. {device.device_name} connected, Boss.",
            blocking=False,
        )

    async def _on_device_disconnect(self, device) -> None:
        log.info(
            "FRIDAY device disconnected  name=%s  id=%s",
            device.device_name, device.device_id,
        )
        _jarvis_speak("FRIDAY: phone disconnected, Boss.", blocking=False)

    async def _on_result(self, device_id: str, payload: dict) -> None:
        log.debug(
            "FRIDAY result hook  device=%s  status=%s  payload=%s",
            device_id, payload.get("status"), payload,
        )

    # ── Status ────────────────────────────────────────────────────────────────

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
