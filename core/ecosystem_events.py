"""
Shared vocabulary for the JARVIS / VISION / FRIDAY ecosystem event bus.

Canonical topic strings are snake_case. Legacy PascalCase names are accepted
everywhere and normalized at publish/subscribe time.
"""

from __future__ import annotations

import re
from enum import Enum
from typing import Dict, TypedDict


class Subsystem(str, Enum):
    JARVIS = "jarvis"
    VISION = "vision"
    FRIDAY = "friday"
    VERONICA = "veronica"


# Explicit remaps where auto PascalCase→snake would not match product vocabulary.
_TOPIC_ALIASES: Dict[str, str] = {
    "FridayNotification": "notification_received",
    "AppChanged": "app_opened",
    # Environment-awareness subsystem publishes dotted "env.*" topics; core
    # subscribers listen for the snake_case names below.
    "env.presence_changed": "presence_changed",
    "env.app_changed": "app_opened",
    # FRIDAY phone telemetry is consumed by the dashboard as device telemetry.
    "FridayDeviceStatus": "device_telemetry",
    # Legacy subscriber names → topics that are actually published.
    "UserCommandReceived": "user_command",
}


def canonical_topic(name: str) -> str:
    """Return the single canonical topic key for publish/subscribe and logs."""
    if not name:
        return name
    if name in _TOPIC_ALIASES:
        return _TOPIC_ALIASES[name]
    if re.fullmatch(r"[a-z][a-z0-9_]*", name):
        return name
    step = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    step = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", step)
    return step.replace("__", "_").lower()


# Well-known topics (optional typing helpers; payloads remain dicts at runtime).
class Topics:
    NOTIFICATION_RECEIVED = "notification_received"
    USER_IDLE = "user_idle"
    USER_ACTIVE = "user_active"
    APP_OPENED = "app_opened"
    BATTERY_LOW = "battery_low"
    INCOMING_CALL = "incoming_call"
    MICROPHONE_ACTIVITY = "microphone_activity"
    SCREEN_CONTEXT_CHANGED = "screen_context_changed"
    VERONICA_INITIATIVE_FIRED = "veronica_initiative_fired"
    VERONICA_FEEDBACK_RECEIVED = "veronica_feedback_received"


class NotificationReceivedPayload(TypedDict, total=False):
    device_id: str
    notification_id: int
    app_name: str
    title: str
    text: str
    posted_at: str


class UserIdlePayload(TypedDict, total=False):
    seconds: float


AppChangedPayload = TypedDict(
    "AppChangedPayload",
    {"from": str, "to": str},
    total=False,
)
