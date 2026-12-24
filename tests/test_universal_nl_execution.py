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
    # open_app is now handled through the capability registry with sandbox validation.
    for intent in ("lock", "sleep", "shutdown", "system_action", "close_app", "chat"):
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


# ── 8. Code-writing requests create real files ──────────────────────────────


def test_classify_write_code_uses_desktop_and_task() -> None:
    from cognition.command_intent import classify_command

    result = classify_command(
        "write a python code for swap 2 numbers with 3 to 4 different method and save it in desktop folder ?"
    )
    assert result is not None
    assert result["intent"] == "write_code"
    entities = result["entities"]
    path = entities["file_path"].replace("\\", "/").lower()
    assert path.endswith("/desktop/swap_2_numbers.py")
    assert entities["language"] == "python"
    assert "swap 2 numbers" in entities["task"].lower()


def test_classify_write_code_explicit_c_drive_folder() -> None:
    from cognition.command_intent import classify_command

    result = classify_command("write a python program to find maximum of 2 numbers and save it into C folder")
    assert result is not None
    assert result["intent"] == "write_code"
    assert result["entities"]["file_path"].lower().startswith("c:\\")


def test_write_code_dispatch_generates_and_writes_file(tmp_path, monkeypatch) -> None:
    import cognition.capability_registry as registry

    target = tmp_path / "swap.py"
    sa = MagicMock()
    sa.write_file.return_value = (True, f"Successfully saved code to {target}, Boss.")
    generated = "def swap(a, b):\n    return b, a\n"
    monkeypatch.setattr(registry, "_generate_code_with_ai", lambda *a, **k: generated)

    res = dispatch_semantic_intent(
        {
            "intent": "write_code",
            "entities": {
                "file_path": str(target),
                "task": "swap two numbers",
                "language": "python",
            },
            "confidence": 90,
        },
        system_actions=sa,
    )

    assert res is not None and res.ok
    assert res.data["file_path"] == str(target)
    sa.write_file.assert_called_once_with(str(target), generated)


def test_write_code_fails_honestly_without_ai(tmp_path, monkeypatch) -> None:
    import cognition.capability_registry as registry

    target = tmp_path / "swap.py"
    sa = MagicMock()
    monkeypatch.setattr(registry, "_generate_code_with_ai", lambda *a, **k: None)

    res = dispatch_semantic_intent(
        {
            "intent": "write_code",
            "entities": {"file_path": str(target), "task": "swap two numbers"},
            "confidence": 90,
        },
        system_actions=sa,
    )

    assert res is not None and not res.ok
    assert res.status == "failed"
    sa.write_file.assert_not_called()


def test_write_code_resolves_relative_desktop_path(tmp_path, monkeypatch) -> None:
    import cognition.capability_registry as registry
    from core.sandbox import SecureExecutionSandbox

    monkeypatch.setattr(
        SecureExecutionSandbox,
        "_resolve_known_user_folder",
        classmethod(lambda cls, profile, folder: str(tmp_path / folder)),
    )
    sa = MagicMock()
    sa.write_file.return_value = (True, "saved")

    res = dispatch_semantic_intent(
        {
            "intent": "write_code",
            "entities": {
                "file_path": "Desktop/swap.py",
                "task": "swap",
                "code": "x = 1",
            },
            "confidence": 90,
        },
        system_actions=sa,
    )

    assert res is not None and res.ok
    sa.write_file.assert_called_once_with(str(tmp_path / "Desktop" / "swap.py"), "x = 1")


# ── 9. Mixed question + command inputs run both halves ──────────────────────


def test_mixed_question_and_command_plans_and_executes_both(monkeypatch) -> None:
    from cognition.execution_planner import ExecutionOrchestrator, plan_multi_step
    from interfaces.chat_manager import ChatManager

    plan = plan_multi_step("what is AI and open brave", llm_fn=lambda **k: None)
    assert plan is not None
    assert [s.intent for s in plan.steps] == ["answer_question", "open_app"]

    monkeypatch.setattr(
        ChatManager,
        "generate_ai_response",
        staticmethod(lambda text, context=None: "AI is machine intelligence."),
    )
    sa = MagicMock()
    sa.open_app.return_value = (True, "Opening brave, Boss.")

    res = ExecutionOrchestrator.execute_plan(plan, dispatch_kwargs={"system_actions": sa})

    assert res.status in ("success", "partial")
    messages = " ".join(r.message for _, r in res.step_results)
    assert "AI is machine intelligence." in messages
    assert "Opening brave" in messages
    sa.open_app.assert_called_once_with("brave")


def test_answer_question_dispatch_uses_chat_manager(monkeypatch) -> None:
    from interfaces.chat_manager import ChatManager

    monkeypatch.setattr(
        ChatManager,
        "generate_ai_response",
        staticmethod(lambda text, context=None: "AI is machine intelligence."),
    )
    res = dispatch_semantic_intent(
        {
            "intent": "answer_question",
            "entities": {"question": "what is AI"},
            "confidence": 90,
        }
    )
    assert res is not None and res.ok
    assert "AI is machine intelligence." in res.message


def test_open_app_dispatch_handles_app_alias() -> None:
    sa = MagicMock()
    sa.open_app.return_value = (True, "Opening brave, Boss.")
    res = dispatch_semantic_intent(
        {"intent": "open_app", "entities": {"app": "brave"}, "confidence": 80},
        system_actions=sa,
    )
    assert res is not None and res.ok
    sa.open_app.assert_called_once_with("brave")


# ── 9b. Leading-"open" multi-step requests split into every operation ───────


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "open brave and tell me battery percentage",
            [("open_app", "brave"), ("get_system_info", "battery")],
        ),
        (
            "open brave and check battery",
            [("open_app", "brave"), ("get_system_info", "battery")],
        ),
        (
            "open brave and check my CPU usage",
            [("open_app", "brave"), ("get_system_info", "cpu")],
        ),
        (
            "open brave and what is AI",
            [("open_app", "brave"), ("answer_question", "what is AI")],
        ),
    ],
)
def test_leading_open_multi_step_plans_all_operations(text, expected) -> None:
    from cognition.execution_planner import is_multi_step_candidate, plan_multi_step

    assert is_multi_step_candidate(text) is True
    plan = plan_multi_step(text, llm_fn=lambda **k: None)
    assert plan is not None
    assert len(plan.steps) == len(expected)
    for step, (intent, detail) in zip(plan.steps, expected):
        assert step.intent == intent
        value = step.entities.get("app") or step.entities.get("info_type") or step.entities.get("query")
        assert value == detail


@pytest.mark.parametrize(
    "text",
    [
        "open brave and tell me battery percentage",
        "open brave and what is AI",
        "open brave and check battery",
    ],
)
def test_leading_open_multi_step_never_claimed_as_single_open_app(text) -> None:
    from cognition.command_intent import classify_command

    result = classify_command(text)
    if result is not None:
        assert result.get("intent") != "open_app"
        assert result.get("intent") != "get_system_info"


# ── 10. Sandbox trusts the real (possibly OneDrive) Desktop only ────────────


def test_sandbox_allows_onedrive_desktop_but_denies_drive_root() -> None:
    import os

    from core.sandbox import SecureExecutionSandbox

    assert SecureExecutionSandbox.is_safe_path("C:\\max.py", SecureExecutionSandbox.OPEN_APP_POLICY) is False
    desktop = SecureExecutionSandbox._resolve_known_user_folder(os.environ.get("USERPROFILE", ""), "Desktop")
    if desktop:
        assert (
            SecureExecutionSandbox.is_safe_path(
                os.path.join(desktop, "max.py"),
                SecureExecutionSandbox.OPEN_APP_POLICY,
            )
            is True
        )
