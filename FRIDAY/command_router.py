"""
friday/command_router.py — Maps natural-language intents → structured phone actions.

The router receives a raw text command (with the "friday " prefix already
stripped) and returns a (action, params) tuple ready to be sent to the
Android app via the WebSocket server.

Design
──────
• Rule-based fast path  — handles the most common commands with zero AI cost.
• Extensible            — add new intent blocks without touching other code.
• Returns None          — if the command is unrecognised (caller decides fallback).

Supported actions (sent to Flutter app)
────────────────────────────────────────
    flash           { state: "on" | "off" | "toggle" }
    call            { contact: str }
    sms             { contact: str, message: str }
    volume          { direction: "up" | "down" | "mute" | "unmute", steps: int }
    brightness      { level: int (0-100) | direction: "up" | "down" }
    wifi            { state: "on" | "off" | "toggle" }
    bluetooth       { state: "on" | "off" | "toggle" }
    hotspot         { state: "on" | "off" | "toggle" }
    dnd             { state: "on" | "off" | "toggle" }
    screenshot      {}
    open_app        { package: str | name: str }
    alarm           { time: str, label: str }
    timer           { duration_seconds: int }
    battery_status  {}
    location_share  { contact: str }
    media           { action: "play" | "pause" | "next" | "previous" }
"""

from __future__ import annotations

import re
import logging
from typing import Any

log = logging.getLogger("friday.router")

# ── Type alias ────────────────────────────────────────────────────────────────
RouteResult = tuple[str, dict[str, Any]] | None   # (action, params) or None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _match(pattern: str, text: str) -> re.Match | None:
    return re.search(pattern, text, re.IGNORECASE)


def _toggle_state(text: str, keyword: str) -> str:
    """Return 'on', 'off', or 'toggle' based on surrounding words."""
    if _match(r"\b(turn on|enable|switch on|activate)\b", text):
        return "on"
    if _match(r"\b(turn off|disable|switch off|deactivate)\b", text):
        return "off"
    return "toggle"


# ── Intent handlers ───────────────────────────────────────────────────────────

def _route_flash(text: str) -> RouteResult:
    if not _match(r"\bflash(light)?\b", text):
        return None
    return "flash", {"state": _toggle_state(text, "flash")}


def _route_call(text: str) -> RouteResult:
    m = _match(r"\bcall\s+(.+)", text)
    if not m:
        return None
    contact = m.group(1).strip().rstrip(".")
    return "call", {"contact": contact}


def _route_sms(text: str) -> RouteResult:
    # "send sms/message/text to <contact> saying/:<message>"
    m = _match(
        r"\b(?:send\s+(?:sms|message|text)|text)\s+(?:to\s+)?(.+?)"
        r"(?:\s+(?:saying|:)\s+(.+))?$",
        text,
    )
    if not m:
        return None
    contact = m.group(1).strip()
    message = (m.group(2) or "").strip()
    return "sms", {"contact": contact, "message": message}


def _route_volume(text: str) -> RouteResult:
    if not _match(r"\bvolume\b", text):
        return None
    if _match(r"\b(mute|silence)\b", text):
        return "volume", {"direction": "mute", "steps": 0}
    if _match(r"\bunmute\b", text):
        return "volume", {"direction": "unmute", "steps": 0}
    direction = "up" if _match(r"\b(up|increase|raise|louder)\b", text) else "down"
    m = _match(r"(\d+)\s*(?:step|level|notch|percent|%)?", text)
    steps = int(m.group(1)) if m else 1
    return "volume", {"direction": direction, "steps": steps}


def _route_brightness(text: str) -> RouteResult:
    if not _match(r"\bbrightness\b", text):
        return None
    m = _match(r"(\d+)\s*(?:%|percent)?", text)
    if m:
        return "brightness", {"level": int(m.group(1))}
    direction = "up" if _match(r"\b(up|increase|raise|higher)\b", text) else "down"
    return "brightness", {"direction": direction}


def _route_wifi(text: str) -> RouteResult:
    if not _match(r"\bwi-?fi\b", text):
        return None
    return "wifi", {"state": _toggle_state(text, "wifi")}


def _route_bluetooth(text: str) -> RouteResult:
    if not _match(r"\bbluetooth\b", text):
        return None
    return "bluetooth", {"state": _toggle_state(text, "bluetooth")}


def _route_hotspot(text: str) -> RouteResult:
    if not _match(r"\b(hotspot|tethering)\b", text):
        return None
    return "hotspot", {"state": _toggle_state(text, "hotspot")}


def _route_dnd(text: str) -> RouteResult:
    if not _match(r"\b(do not disturb|dnd|silent mode)\b", text):
        return None
    return "dnd", {"state": _toggle_state(text, "dnd")}


def _route_screenshot(text: str) -> RouteResult:
    if not _match(r"\b(screenshot|screen shot|capture screen)\b", text):
        return None
    return "screenshot", {}


def _route_open_app(text: str) -> RouteResult:
    m = _match(r"\bopen\s+(.+)", text)
    if not m:
        return None
    app_name = m.group(1).strip()
    return "open_app", {"name": app_name}


def _route_alarm(text: str) -> RouteResult:
    m = _match(r"\bset\s+(?:an?\s+)?alarm\s+(?:for\s+)?(.+)", text)
    if not m:
        return None
    time_str = m.group(1).strip()
    return "alarm", {"time": time_str, "label": "JARVIS alarm"}


def _route_timer(text: str) -> RouteResult:
    m = _match(
        r"\bset\s+(?:a\s+)?timer\s+(?:for\s+)?(\d+)\s*(second|minute|hour)s?",
        text,
    )
    if not m:
        return None
    amount = int(m.group(1))
    unit   = m.group(2).lower()
    multipliers = {"second": 1, "minute": 60, "hour": 3600}
    seconds = amount * multipliers.get(unit, 1)
    return "timer", {"duration_seconds": seconds}


def _route_battery(text: str) -> RouteResult:
    if not _match(r"\bbattery\b", text):
        return None
    return "battery_status", {}


def _route_media(text: str) -> RouteResult:
    if _match(r"\b(play|resume)\b", text):
        return "media", {"action": "play"}
    if _match(r"\b(pause|stop)\b", text):
        return "media", {"action": "pause"}
    if _match(r"\b(next|skip)\b", text):
        return "media", {"action": "next"}
    if _match(r"\b(previous|prev|back)\b", text):
        return "media", {"action": "previous"}
    return None


# ── Ordered pipeline ──────────────────────────────────────────────────────────

_HANDLERS = [
    _route_flash,
    _route_call,
    _route_sms,
    _route_volume,
    _route_brightness,
    _route_wifi,
    _route_bluetooth,
    _route_hotspot,
    _route_dnd,
    _route_screenshot,
    _route_open_app,
    _route_alarm,
    _route_timer,
    _route_battery,
    _route_media,
]


# ── Public API ────────────────────────────────────────────────────────────────

class CommandRouter:
    """
    Routes a stripped FRIDAY command to a (action, params) pair.

    Usage
    ─────
        router = CommandRouter()
        result = router.route("turn on flash")
        # → ("flash", {"state": "on"})

        result = router.route("call mom")
        # → ("call", {"contact": "mom"})

        result = router.route("gibberish xyz")
        # → None
    """

    def route(self, text: str) -> RouteResult:
        """
        Try each handler in order; return the first match.

        Args:
            text: Command text with "friday " prefix already stripped.

        Returns:
            (action, params) tuple, or None if unrecognised.
        """
        text = text.strip().lower()
        for handler in _HANDLERS:
            result = handler(text)
            if result is not None:
                action, params = result
                log.debug("Routed  text=%r  →  action=%s  params=%s", text, action, params)
                return action, params

        log.warning("No route found for: %r", text)
        return None
