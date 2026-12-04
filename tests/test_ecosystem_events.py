"""Tests for the shared event vocabulary.

`canonical_topic` is the contract every subsystem relies on: JARVIS, VISION,
and FRIDAY all publish and subscribe through it, so a change in how a topic
name is normalized silently breaks event delivery across the whole
ecosystem. These tests pin that behaviour down.
"""

from __future__ import annotations

import pytest

from core.ecosystem_events import Subsystem, Topics, canonical_topic


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("app_opened", "app_opened"),
        ("AppOpened", "app_opened"),
        ("UserIdle", "user_idle"),
        ("userIdle", "user_idle"),
        ("NotificationReceived", "notification_received"),
        ("ScreenContextChanged", "screen_context_changed"),
        ("IncomingCall", "incoming_call"),
        ("BatteryLow", "battery_low"),
        ("MicrophoneActivity", "microphone_activity"),
    ],
)
def test_pascal_case_and_snake_case_normalize_alike(raw: str, expected: str) -> None:
    """A topic means the same thing however it is spelled."""
    assert canonical_topic(raw) == expected


def test_canonical_topic_is_idempotent() -> None:
    """Normalizing an already-canonical topic must not change it."""
    topic = "app_opened"
    assert canonical_topic(canonical_topic(topic)) == topic


def test_canonical_topic_preserves_empty_input() -> None:
    """An empty topic stays empty rather than becoming a placeholder."""
    assert canonical_topic("") == ""


def test_explicit_alias_overrides_generic_conversion() -> None:
    """Product vocabulary wins over the generic PascalCase rule."""
    assert canonical_topic("FridayNotification") == "notification_received"
    assert canonical_topic("AppChanged") == "app_opened"


def test_known_topics_are_already_canonical() -> None:
    """Every advertised topic must survive normalization unchanged."""
    for name in (
        Topics.NOTIFICATION_RECEIVED,
        Topics.USER_IDLE,
        Topics.USER_ACTIVE,
        Topics.APP_OPENED,
        Topics.BATTERY_LOW,
        Topics.INCOMING_CALL,
        Topics.MICROPHONE_ACTIVITY,
        Topics.SCREEN_CONTEXT_CHANGED,
    ):
        assert canonical_topic(name) == name


def test_subsystem_values_are_lowercase_strings() -> None:
    """Subsystem is a str enum so it serialises straight into JSON."""
    assert Subsystem.JARVIS.value == "jarvis"
    assert Subsystem.VISION.value == "vision"
    assert Subsystem.FRIDAY.value == "friday"
    assert Subsystem.VERONICA.value == "veronica"
    assert Subsystem.JARVIS == "jarvis"


def test_topic_conversion_does_not_double_underscore() -> None:
    """A doubled separator must collapse to a single one."""
    assert "__" not in canonical_topic("Some__Event")
