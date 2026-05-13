"""
FRIDAY/friday_core/command_router.py
─────────────────────────────────────
Maps natural-language FRIDAY commands → structured ParsedCommand objects.

Design principles
─────────────────
• ParsedCommand dataclass  — clean action + payload, never a raw tuple.
• Canonical action names   — snake_case verbs that the Flutter app switches on.
  e.g. "friday turn on flashlight" → action="flashlight_on"
• Rule-based fast path     — zero AI cost, deterministic, testable.
• Ordered handler pipeline — add a new _route_* function + register in
  _HANDLERS; nothing else needs to change.
• Hard firewall            — returns ParsedCommand(routed=False) when no
  handler matches; caller must NOT fall through to desktop execution.
• Structured logging       — every parse decision is logged at DEBUG with
  the raw text, matched handler, action, and payload.

Canonical action reference (sent to Flutter app)
─────────────────────────────────────────────────
  flashlight_on / flashlight_off / flashlight_toggle
  call                  { contact: str }
  sms                   { contact: str, message: str }
  volume_up             { steps: int }
  volume_down           { steps: int }
  volume_mute           {}
  volume_unmute         {}
  volume_set            { level: int (0-100) }
  brightness_set        { level: int (0-100) }
  brightness_up         {}
  brightness_down       {}
  brightness_auto_on / brightness_auto_off / brightness_auto_toggle
  wifi_on / wifi_off / wifi_toggle / wifi_status
  bluetooth_on / bluetooth_off / bluetooth_toggle / bluetooth_status
  hotspot_on / hotspot_off / hotspot_toggle / hotspot_status
  dnd_on / dnd_off / dnd_toggle
  screenshot            {}
  open_app              { name: str }
  alarm_set             { time: str, label: str }
  alarm_cancel          {}
  timer_set             { duration_seconds: int }
  battery_status        {}
  media_play / media_pause / media_stop / media_next / media_previous
  whatsapp_contact      { contact: str, message: str }
  location_share        { contact: str }
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger("friday.router")


# ── ParsedCommand ─────────────────────────────────────────────────────────────

@dataclass
class ParsedCommand:
    """
    The result of routing a raw FRIDAY command.

    Attributes
    ──────────
    routed      : False means no handler matched — caller must NOT execute
                  anything on the desktop; FRIDAY owns this command entirely.
    action      : Canonical snake_case action name (e.g. "flashlight_on").
    payload     : Structured parameters for the action.
    raw_text    : Original stripped text (after "friday " prefix removed).
    handler     : Name of the _route_* function that matched (for logging).
    parse_id    : UUID for correlating log lines across the pipeline.
    parsed_at   : Unix timestamp of when routing completed.
    """
    routed:    bool
    action:    str                  = ""
    payload:   dict[str, Any]       = field(default_factory=dict)
    raw_text:  str                  = ""
    handler:   str                  = ""
    parse_id:  str                  = field(default_factory=lambda: str(uuid.uuid4())[:8])
    parsed_at: float                = field(default_factory=time.time)

    def __str__(self) -> str:
        if not self.routed:
            return f"[FRIDAY] UNROUTED  text={self.raw_text!r}"
        return (
            f"[FRIDAY] action={self.action}  "
            f"payload={self.payload}  "
            f"handler={self.handler}  "
            f"id={self.parse_id}"
        )


# ── Internal helpers ──────────────────────────────────────────────────────────

def _match(pattern: str, text: str) -> re.Match | None:
    return re.search(pattern, text, re.IGNORECASE)


def _state(text: str) -> str:
    """Resolve on / off / toggle from surrounding words."""
    if _match(r"\b(turn on|enable|switch on|activate|start)\b", text):
        return "on"
    if _match(r"\b(turn off|disable|switch off|deactivate|stop)\b", text):
        return "off"
    # Voice shorthand: "bluetooth on", "wifi off", "hotspot on" (no "turn on" prefix)
    if _match(r"(?:^|\s)\bon\s*$", text):
        return "on"
    if _match(r"(?:^|\s)\boff\s*$", text):
        return "off"
    return "toggle"


def _make(action: str, payload: dict | None = None) -> tuple[str, dict]:
    return action, payload or {}


# ── Intent handlers ───────────────────────────────────────────────────────────
# Each handler receives the lowercased, stripped text (prefix already removed).
# Returns (action, payload) on match, or None to pass to the next handler.

def _route_flashlight(text: str) -> tuple[str, dict] | None:
    if not _match(r"\bflash(light)?\b", text):
        return None
    s = _state(text)
    action = f"flashlight_{s}"          # flashlight_on / flashlight_off / flashlight_toggle
    return _make(action)


def _route_call(text: str) -> tuple[str, dict] | None:
    m = _match(r"\bcall\s+(.+)", text)
    if not m:
        return None
    contact = m.group(1).strip().rstrip(".,")
    return _make("call", {"contact": contact})


def _route_sms(text: str) -> tuple[str, dict] | None:
    m = _match(
        r"\b(?:send\s+(?:sms|message|text)|text)\s+(?:to\s+)?(.+?)"
        r"(?:\s+(?:saying|:)\s+(.+))?$",
        text,
    )
    if not m:
        return None
    contact = m.group(1).strip().rstrip(".,")
    message = (m.group(2) or "").strip()
    return _make("sms", {"contact": contact, "message": message})


def _route_volume(text: str) -> tuple[str, dict] | None:
    if not _match(r"\bvolume\b", text):
        return None
    if _match(r"\bunmute\b", text):
        return _make("volume_unmute")
    if _match(r"\b(mute|silence)\b", text):
        return _make("volume_mute")
    m_level = _match(
        r"\b(?:set\s+)?volume\s+to\s+(\d+)\s*(?:%|percent)?\b",
        text,
    )
    if m_level:
        return _make(
            "volume_set",
            {"level": min(100, max(0, int(m_level.group(1))))},
        )
    m_steps = _match(r"(\d+)\s*(?:step|level|notch|percent|%)?", text)
    steps = int(m_steps.group(1)) if m_steps else 1
    if _match(r"\b(up|increase|raise|louder|higher)\b", text):
        return _make("volume_up", {"steps": steps})
    return _make("volume_down", {"steps": steps})


def _route_brightness(text: str) -> tuple[str, dict] | None:
    has_brightness_word = _match(r"\bbrightness\b", text)
    auto_phrase = _match(
        r"\b(auto\s+brightness|adaptive\s+brightness|brightness\s+auto)\b",
        text,
    )
    if auto_phrase or (
        has_brightness_word and _match(r"\b(auto|adaptive)\b", text)
    ):
        return _make(f"brightness_auto_{_state(text)}")
    if not has_brightness_word:
        return None
    m = _match(r"(\d+)\s*(?:%|percent)?", text)
    if m:
        return _make("brightness_set", {"level": min(100, int(m.group(1)))})
    if _match(r"\b(up|increase|raise|higher)\b", text):
        return _make("brightness_up")
    return _make("brightness_down")


def _route_wifi(text: str) -> tuple[str, dict] | None:
    if not _match(r"\bwi-?fi\b", text):
        return None
    if _match(r"\bstatus\b", text):
        return _make("wifi_status")
    return _make(f"wifi_{_state(text)}")


def _route_bluetooth(text: str) -> tuple[str, dict] | None:
    if not _match(r"\bbluetooth\b", text):
        return None
    if _match(r"\bstatus\b", text):
        return _make("bluetooth_status")
    return _make(f"bluetooth_{_state(text)}")


def _route_hotspot(text: str) -> tuple[str, dict] | None:
    if not _match(r"\b(hotspot|tethering)\b", text):
        return None
    if _match(r"\bstatus\b", text):
        return _make("hotspot_status")
    return _make(f"hotspot_{_state(text)}")


def _route_dnd(text: str) -> tuple[str, dict] | None:
    if not _match(r"\b(do not disturb|dnd|silent mode)\b", text):
        return None
    return _make(f"dnd_{_state(text)}")


def _route_screenshot(text: str) -> tuple[str, dict] | None:
    if not _match(r"\b(screenshot|screen\s*shot|capture\s*screen)\b", text):
        return None
    return _make("screenshot")


def _route_open_app(text: str) -> tuple[str, dict] | None:
    m = _match(r"\bopen\s+(.+)", text)
    if not m:
        return None
    return _make("open_app", {"name": m.group(1).strip()})


def _route_alarm_cancel(text: str) -> tuple[str, dict] | None:
    if not _match(
        r"\b(cancel|delete|remove|turn\s+off)\s+(?:the\s+)?alarm\b",
        text,
    ):
        return None
    return _make("alarm_cancel")


def _route_alarm(text: str) -> tuple[str, dict] | None:
    m = _match(r"\bset\s+(?:an?\s+)?alarm\s+(?:for\s+)?(.+)", text)
    if not m:
        return None
    return _make("alarm_set", {"time": m.group(1).strip(), "label": "JARVIS alarm"})


def _route_timer(text: str) -> tuple[str, dict] | None:
    m = _match(
        r"\bset\s+(?:a\s+)?timer\s+(?:for\s+)?(\d+)\s*(second|minute|hour)s?",
        text,
    )
    if not m:
        return None
    multipliers = {"second": 1, "minute": 60, "hour": 3600}
    seconds = int(m.group(1)) * multipliers.get(m.group(2).lower(), 1)
    return _make("timer_set", {"duration_seconds": seconds})


def _route_battery(text: str) -> tuple[str, dict] | None:
    if not _match(r"\bbattery\b", text):
        return None
    return _make("battery_status")


def _route_location(text: str) -> tuple[str, dict] | None:
    m = _match(r"\b(?:share|send)\s+(?:my\s+)?location\s+(?:to|with)\s+(.+)", text)
    if not m:
        return None
    return _make("location_share", {"contact": m.group(1).strip().rstrip(".,")})


def _route_test(text: str) -> tuple[str, dict] | None:
    """Connectivity test — "friday test" sends a ping to the phone."""
    if not _match(r"^test$", text):
        return None
    return _make("test", {"message": "Hello from JARVIS"})

def _route_whatsapp_contact(text: str) -> tuple[str, dict] | None:
    m = _match(
        r"\bwhatsapp\s+(?:contact|message|chat)\s+(?:with\s+)?(.+)",
        text,
    )
    if not m:
        return None
    tail = m.group(1).strip().rstrip(".,")
    msg_m = _match(r"(.+?)\s+(?:saying|with\s+text|:)\s+(.+)$", tail)
    if msg_m:
        return _make(
            "whatsapp_contact",
            {"contact": msg_m.group(1).strip(), "message": msg_m.group(2).strip()},
        )
    return _make("whatsapp_contact", {"contact": tail, "message": ""})


def _route_media(text: str) -> tuple[str, dict] | None:
    if _match(r"\b(play|resume)\b", text):
        return _make("media_play")
    if _match(r"\bpause\b", text):
        return _make("media_pause")
    if _match(r"\bstop\b", text):
        return _make("media_stop")
    if _match(r"\b(next|skip)\b", text):
        return _make("media_next")
    if _match(r"\b(previous|prev|back)\b", text):
        return _make("media_previous")
    return None


# ── Handler registry ──────────────────────────────────────────────────────────
# Order matters — more specific handlers should come before general ones.

_HANDLERS: list[tuple[str, Any]] = [
    ("flashlight",  _route_flashlight),
    ("call",        _route_call),
    ("sms",         _route_sms),
    ("whatsapp",    _route_whatsapp_contact),
    ("volume",      _route_volume),
    ("brightness",  _route_brightness),
    ("wifi",        _route_wifi),
    ("bluetooth",   _route_bluetooth),
    ("hotspot",     _route_hotspot),
    ("dnd",         _route_dnd),
    ("screenshot",  _route_screenshot),
    ("open_app",    _route_open_app),
    ("alarm_cancel", _route_alarm_cancel),
    ("alarm",       _route_alarm),
    ("timer",       _route_timer),
    ("battery",     _route_battery),
    ("location",    _route_location),
    ("test",        _route_test),       # connectivity test — "friday test"
    ("media",       _route_media),
]


# ── Public API ────────────────────────────────────────────────────────────────

class CommandRouter:
    """
    Routes a stripped FRIDAY command to a ParsedCommand.

    Usage
    ─────
        router = CommandRouter()

        cmd = router.route("turn on flashlight")
        # cmd.routed  → True
        # cmd.action  → "flashlight_on"
        # cmd.payload → {}

        cmd = router.route("call mom")
        # cmd.action  → "call"
        # cmd.payload → {"contact": "mom"}

        cmd = router.route("gibberish xyz")
        # cmd.routed  → False   ← caller must NOT execute on desktop

    Adding a new intent
    ───────────────────
        1. Write a _route_<name>(text) → tuple | None function above.
        2. Add ("name", _route_<name>) to _HANDLERS.
        Done — nothing else changes.
    """

    def route(self, raw_text: str) -> ParsedCommand:
        """
        Parse raw_text and return a ParsedCommand.

        Args:
            raw_text: Command text with "friday " prefix already stripped.

        Returns:
            ParsedCommand with routed=True on success, routed=False otherwise.
            Either way the command is OWNED by FRIDAY — never falls through
            to desktop JARVIS execution.
        """
        text = raw_text.strip().lower()

        for handler_name, handler_fn in _HANDLERS:
            result = handler_fn(text)
            if result is not None:
                action, payload = result
                cmd = ParsedCommand(
                    routed   = True,
                    action   = action,
                    payload  = payload,
                    raw_text = raw_text,
                    handler  = handler_name,
                )
                log.info(
                    "FRIDAY route  id=%s  text=%r  handler=%s  "
                    "action=%s  payload=%s",
                    cmd.parse_id, raw_text, handler_name, action, payload,
                )
                return cmd

        # No handler matched
        cmd = ParsedCommand(routed=False, raw_text=raw_text)
        log.warning(
            "FRIDAY no route  id=%s  text=%r  "
            "(command stays with FRIDAY — desktop execution blocked)",
            cmd.parse_id, raw_text,
        )
        return cmd
