"""Capability-wide evaluation suite for Universal Natural Language Execution."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from cognition.capability_registry import (
    CAPABILITY_CATALOG,
    dispatch_semantic_intent,
    get_spec,
    list_capabilities,
)


def test_capability_catalog_covers_all_core_domains() -> None:
    intents = {spec.intent for spec in list_capabilities()}
    expected = {
        "list_tasks",
        "add_task",
        "read_email",
        "list_calendar",
        "search_contacts",
        "find_drive_file",
        "youtube_channel",
        "get_weather",
        "get_system_info",
        "system_health",
        "find_file",
        "list_scheduled",
        "media_control",
        "translate",
    }
    assert expected.issubset(intents)
    assert len(CAPABILITY_CATALOG) == len(intents)


@pytest.mark.parametrize(
    "intent,entities,expected_method,expected_msg",
    [
        ("list_tasks", {}, "list_tasks", "1. Buy milk"),
        ("add_task", {"task_title": "Call mom"}, "add_task", "Added task 'Call mom', Boss."),
        ("read_email", {}, "unread_email_summary", "Your inbox is clear, Boss."),
        ("list_calendar", {}, "calendar_summary", "No events today."),
        ("search_contacts", {"query": "Raj"}, "search_contacts", "Raj <raj@example.com>"),
        ("find_drive_file", {"query": "invoice"}, "find_drive_file", "f1  invoice.pdf"),
        ("youtube_channel", {}, "youtube_channel", "Channel 'Test': 100 subscribers"),
    ],
)
def test_google_capabilities_dispatch_cleanly(
    intent: str,
    entities: dict,
    expected_method: str,
    expected_msg: str,
) -> None:
    gsvc = MagicMock()
    getattr(gsvc, expected_method).return_value = expected_msg
    res = dispatch_semantic_intent(
        {"type": "command", "intent": intent, "entities": entities, "confidence": 92},
        google_services=gsvc,
    )
    assert res is not None
    assert res.ok is True
    assert res.status == "success"
    assert res.message == expected_msg
    getattr(gsvc, expected_method).assert_called_once()


def test_google_failure_reports_honest_failed_status() -> None:
    gsvc = MagicMock()
    gsvc.list_tasks.return_value = "Sorry Boss, your tasks needs a fresh Google sign-in: expired."
    res = dispatch_semantic_intent(
        {"type": "command", "intent": "list_tasks", "entities": {}, "confidence": 95},
        google_services=gsvc,
    )
    assert res is not None
    assert res.ok is False
    assert res.status == "failed"
    assert "sign-in" in res.message


@pytest.mark.parametrize(
    "intent",
    ["add_task", "search_contacts", "find_drive_file", "find_file", "media_control", "translate"],
)
def test_missing_required_params_returns_needs_info(intent: str) -> None:
    res = dispatch_semantic_intent(
        {"type": "command", "intent": intent, "entities": {}, "confidence": 95},
        google_services=MagicMock(),
        system_actions=MagicMock(),
        media_controller=MagicMock(),
        translator=MagicMock(),
    )
    assert res is not None
    assert res.ok is False
    assert res.status == "needs_info"
    assert res.data.get("missing")
    assert res.message


def test_low_confidence_intent_is_not_executed() -> None:
    gsvc = MagicMock()
    res = dispatch_semantic_intent(
        {"type": "command", "intent": "list_tasks", "entities": {}, "confidence": 40},
        google_services=gsvc,
    )
    assert res is None
    gsvc.list_tasks.assert_not_called()


def test_unregistered_or_sandbox_intents_return_none() -> None:
    # Privileged/sandboxed actions remain owned by SecureExecutionSandbox.
    for intent in ("lock", "sleep", "shutdown", "system_action", "close_app", "open_app", "chat"):
        assert get_spec(intent) is None
        assert (
            dispatch_semantic_intent(
                {"type": "command", "intent": intent, "entities": {}, "confidence": 100},
            )
            is None
        )


def test_system_and_utility_capabilities_dispatch() -> None:
    sa = MagicMock()
    sa.get_weather_info.return_value = "Ahmedabad: 28C, clear"
    sa.get_time_info.return_value = "It is 10:00 AM."
    sa.find_file.return_value = (True, "Found report.pdf")

    mc = MagicMock()
    mc.execute_control.return_value = (True, "Paused")

    sch = MagicMock()
    sch.list_tasks.return_value = ["Morning brief 09:00"]

    tr = MagicMock()
    tr.translate.return_value = "Hola"

    sh = MagicMock()
    sh.get_status.return_value = {
        "safe_mode": False,
        "resources": {"cpu": 12, "ram": 40},
        "services": {"event_bus": {"status": "healthy"}},
    }

    assert dispatch_semantic_intent(
        {"intent": "get_weather", "entities": {"location": "Ahmedabad"}, "confidence": 90},
        system_actions=sa,
    ).ok
    assert dispatch_semantic_intent(
        {"intent": "get_system_info", "entities": {"info_type": "time"}, "confidence": 90},
        system_actions=sa,
    ).ok
    assert dispatch_semantic_intent(
        {"intent": "find_file", "entities": {"query": "report.pdf"}, "confidence": 90},
        system_actions=sa,
    ).ok
    assert dispatch_semantic_intent(
        {"intent": "media_control", "entities": {"action": "pause"}, "confidence": 90},
        media_controller=mc,
    ).ok
    assert dispatch_semantic_intent(
        {"intent": "list_scheduled", "entities": {}, "confidence": 90},
        scheduler_engine=sch,
    ).ok
    assert dispatch_semantic_intent(
        {"intent": "translate", "entities": {"text": "Hello", "language": "Spanish"}, "confidence": 90},
        translator=tr,
    ).ok
    assert dispatch_semantic_intent(
        {"intent": "system_health", "entities": {}, "confidence": 90},
        self_healing_mod=sh,
    ).ok
