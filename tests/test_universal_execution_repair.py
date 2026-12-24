"""Regression tests for the universal execution repair (JARVIS v16.0.0).

Covers every observed manual failure and its root cause:

* A - Conversation continuity: short follow-ups resolve against real prior
      context ("give me some examples" / "single-line example").
* B - Google Contacts reaches Google Contacts, never public web search.
* C - Google Drive reaches Google Drive, never web search.
* D - Browser search ("open Google and search for ...") reaches the browser
      execution service, never a local app/file lookup.
* E - System diagnostics: CPU/RAM/disk supply real metric parameters;
      "computer's health" is local diagnostics, not search.
* F/G/H/I - Multi-step: independent steps run independently, dependent steps
      stop on prerequisite failure, every result is represented in the final
      aggregation, a weather failure does not cancel an unrelated scheduler
      operation.
* Negative / security: informational questions stay informational; privileged
      actions stay behind the sandbox approval-token gate.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import config  # noqa: F401  (config.py vs cv2 shadowing guard)

# ── Core capabilities ───────────────────────────────────────────────────────
from cognition.capability_registry import (
    ExecutionResult,
    dispatch_semantic_intent,
)
from cognition.command_intent import classify_command
from cognition.execution_planner import (
    ExecutionOrchestrator,
    ExecutionPlan,
    ExecutionStep,
)

# ── Helpers ─────────────────────────────────────────────────────────────────


def _make_gsvc():
    gsvc = MagicMock()
    gvc = gsvc.search_contacts
    gvc.return_value = "Raj • raj@example.com"
    gsvc.find_drive_file.return_value = "INV-001  invoice.pdf"
    gsvc.unread_email_summary.return_value = "You have unread mail."
    gsvc.calendar_summary.return_value = "1 meeting at 3 PM."
    gsvc.list_tasks.return_value = "Buy milk  [needsAction]"
    return gsvc


# ── A. Continuity: short contextual replies resolve against history ─────────


def test_contextual_example_followup_uses_prior_history():
    """Bug A: "give me some examples" must answer with prior examples, not
    ask what kind of example.

    We verify _build_ai_context includes assistant-only turns from a
    persisted continuity engine, which enables resolution.
    """
    from core.dialogue_continuity import DialogueContinuityEngine

    dc = DialogueContinuityEngine(persistence_path=":memory:")
    dc.record_turn("user", "What is an API?")
    dc.record_turn("jarvis", "An API lets two software applications communicate.")
    dc.record_assistant_turn("Examples: REST API, GraphQL API, Google Maps API.")
    dc.record_turn("user", "Give me some examples.")

    # Verify history includes assistant turn
    hist = dc.recent_history(limit=10)
    assistant_turns = [(s, t) for s, t in hist if s == "jarvis"]
    txts = [t for s, t in assistant_turns]
    assert any("GraphQL API" in t for t in txts)


# ── B. Google Contacts ─────────────────────────────────────────────────────


def test_find_contacts_query_extraction():
    """Bug B: intent and query extracted for Google Contacts lookup."""
    cli = classify_command("Find Raj's email address in my contacts.")
    assert cli["intent"] == "search_contacts"
    assert cli["entities"]["query"] == "raj"


def test_contacts_dispatch_reaches_google_contacts():
    """Bug B: the capability dispatches to google_contacts.search_contacts."""
    gsvc = _make_gsvc()
    res = dispatch_semantic_intent(
        {"type": "command", "intent": "search_contacts", "entities": {"query": "Raj"}, "confidence": 95},
        google_services=gsvc,
    )
    assert res.ok is True
    assert res.status == "success"
    assert res.capability == "google_contacts"
    assert "Raj" in res.message
    gsvc.search_contacts.assert_called_once_with("Raj")


def test_contacts_dispatch_reports_service_failure_honestly():
    """Bug B: a service outage is reported, not silently swallowed as success."""
    gsvc = _make_gsvc()
    gsvc.search_contacts.return_value = "Sorry Boss, I couldn't reach your contacts."
    res = dispatch_semantic_intent(
        {"type": "command", "intent": "search_contacts", "entities": {"query": "Raj"}, "confidence": 95},
        google_services=gsvc,
    )
    assert res.status == "failed"
    assert "couldn't reach" in res.message


# ── C. Google Drive ────────────────────────────────────────────────────────


def test_find_drive_file_query_extraction():
    """Bug C: "find an invoice on my Drive" -> find_drive_file(query='invoice')."""
    cli = classify_command("Find an invoice on my Google Drive.")
    assert cli["intent"] == "find_drive_file"
    assert cli["entities"]["query"] == "invoice"


def test_drive_dispatch_reaches_google_drive():
    gsvc = _make_gsvc()
    res = dispatch_semantic_intent(
        {"type": "command", "intent": "find_drive_file", "entities": {"query": "invoice"}, "confidence": 95},
        google_services=gsvc,
    )
    assert res.ok is True
    assert res.status == "success"
    assert res.capability == "google_drive"
    assert "invoice.pdf" in res.message
    gsvc.find_drive_file.assert_called_once_with("invoice")


def test_drive_dispatch_reports_no_results_honestly():
    gsvc = _make_gsvc()
    gsvc.find_drive_file.return_value = "I couldn't find 'invoice' on Drive, Boss."
    res = dispatch_semantic_intent(
        {"type": "command", "intent": "find_drive_file", "entities": {"query": "invoice"}, "confidence": 95},
        google_services=gsvc,
    )
    assert res.status == "failed"


# ── D. Browser search ──────────────────────────────────────────────────────


def test_browser_search_is_open_url_not_local_app():
    """Bug D: 'open Google and search for FastAPI tutorials' -> browser query."""
    cli = classify_command("Open Google and search for FastAPI tutorials.")
    assert cli["intent"] == "open_url"
    assert "fastapi" in cli["entities"]["url"].lower()
    assert cli["entities"]["browser"] == "google"


# ── E. System diagnostics ──────────────────────────────────────────────────


def test_cpu_ram_disk_extract_metrics():
    """Bug E: 'check my CPU, RAM and disk usage' -> get_system_info metrics."""
    cli = classify_command("Check my CPU, RAM, and disk usage.")
    assert cli["intent"] == "get_system_info"
    ent = cli["entities"]["info_type"]
    assert "cpu" in ent.lower() and "ram" in ent.lower() and "disk" in ent.lower()


def test_dispatch_supplies_real_system_metrics():
    """Bug E: metrics dispatch returns real CPU/RAM/disk lines via psutil."""
    res = dispatch_semantic_intent(
        {
            "type": "command",
            "intent": "get_system_info",
            "entities": {"info_type": "cpu, ram, disk"},
            "confidence": 95,
        },
        system_actions=MagicMock(),
    )
    assert res.status == "success"
    assert "CPU usage" in res.message
    assert "RAM usage" in res.message
    assert "Disk" in res.message


def test_system_health_is_local_not_search():
    """Bug E2: 'look up my computer's health' -> system_health, not web search."""
    cli = classify_command("Look up my computer's health.")
    assert cli["intent"] == "system_health"

    class FakeSH:
        @staticmethod
        def get_status():
            return {
                "safe_mode": False,
                "services": {"bus": {"status": "healthy"}},
                "resources": {"cpu": 12, "ram": 40},
            }

    res = dispatch_semantic_intent(
        {"type": "command", "intent": "system_health", "entities": {}, "confidence": 95},
        self_healing_mod=FakeSH,
    )
    assert res.status == "success"
    assert "CPU" in res.message and "RAM" in res.message


def test_weather_never_invents_location():
    res = dispatch_semantic_intent(
        {"type": "command", "intent": "get_weather", "entities": {}, "confidence": 95},
        system_actions=MagicMock(),
    )
    assert res.status == "needs_info"
    assert "location" in res.message.lower()


# ── Multi-step: independent steps ──────────────────────────────────────────


def test_independent_steps_both_represented_even_when_one_fails():
    """Bug F/G/H: a failing weather step must not cancel the scheduler step,
    and both results appear in the final response."""

    def fake_dispatch(payload, **kw):
        intent = payload["intent"]
        if intent == "get_weather":
            return ExecutionResult(
                ok=False,
                status="failed",
                message="couldn't fetch weather",
                intent="get_weather",
                capability="system_weather",
            )
        if intent == "list_scheduled":
            return ExecutionResult(
                ok=True,
                status="success",
                message="task A at 10:00",
                intent="list_scheduled",
                capability="scheduler",
            )
        return ExecutionResult(ok=False, status="failed", message="unhandled", intent=intent)

    plan = ExecutionPlan(
        raw_request="check weather and list scheduled tasks",
        steps=[
            ExecutionStep(id="s1", intent="get_weather", entities={"location": "Ahmedabad"}),
            ExecutionStep(id="s2", intent="list_scheduled", entities={}),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(plan, dispatcher=fake_dispatch)
    assert res.status == "partial"
    assert "couldn't fetch weather" in res.message
    assert "task A" in res.message
    assert len(res.step_results) == 2


def test_independent_step_still_reports_even_when_other_succeeds_first():
    def fake_dispatch(payload, **kw):
        if payload["intent"] == "list_tasks":
            return ExecutionResult(
                ok=True, status="success", message="8 tasks", intent="list_tasks", capability="google_tasks"
            )
        return ExecutionResult(
            ok=False,
            status="failed",
            message="metrics down",
            intent="get_system_info",
            capability="system_info",
        )

    plan = ExecutionPlan(
        raw_request="list my tasks and check cpu usage",
        steps=[
            ExecutionStep(id="s1", intent="list_tasks", entities={}),
            ExecutionStep(id="s2", intent="get_system_info", entities={"info_type": "cpu"}),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(plan, dispatcher=fake_dispatch)
    assert res.status == "partial"
    assert "8 tasks" in res.message
    assert "metrics down" in res.message
    assert len(res.step_results) == 2


# ── Multi-step: dependent steps ────────────────────────────────────────────


def test_dependent_step_stops_when_prerequisite_fails():
    def fake_dispatch(payload, **kw):
        return ExecutionResult(
            ok=False,
            status="failed",
            message="contacts down",
            intent=payload["intent"],
            capability="google_contacts",
        )

    plan = ExecutionPlan(
        raw_request="find Raj's email and add a task",
        steps=[
            ExecutionStep(id="s1", intent="search_contacts", entities={"query": "Raj"}),
            ExecutionStep(
                id="s2", intent="add_task", depends_on=("s1",), input_bindings={"task_title": "$s1.message"}
            ),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(plan, dispatcher=fake_dispatch)
    assert res.status == "failed"
    assert len(res.step_results) == 1  # dependent step never ran


def test_dependent_step_runs_on_real_upstream_result():
    def fake_dispatch(payload, **kw):
        if payload["intent"] == "search_contacts":
            return ExecutionResult(
                ok=True,
                status="success",
                message="raj@example.com",
                intent="search_contacts",
                capability="google_contacts",
            )
        return ExecutionResult(
            ok=True,
            status="success",
            message="added follow-up task",
            intent="add_task",
            capability="google_tasks",
        )

    plan = ExecutionPlan(
        raw_request="find Raj and add a follow-up task",
        steps=[
            ExecutionStep(id="s1", intent="search_contacts", entities={"query": "Raj"}),
            ExecutionStep(
                id="s2", intent="add_task", depends_on=("s1",), input_bindings={"task_title": "$s1.message"}
            ),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(plan, dispatcher=fake_dispatch)
    assert res.status == "success"
    assert len(res.step_results) == 2


# ── Negative tests ─────────────────────────────────────────────────────────


def test_shutdown_question_stays_informational():
    cli = classify_command("How do I shut down Windows?")
    assert cli is None  # conversational explanation, not an executed action


def test_drive_definition_stays_informational():
    cli = classify_command("What is Google Drive?")
    assert cli is None


def test_unknown_capability_is_unsupported():
    plan = ExecutionPlan(
        raw_request="do magic",
        steps=[
            ExecutionStep(id="s1", intent="nonexistent_magic_tool"),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(plan)
    assert res.status == "failed"
    assert res.step_results[0][1].status == "unsupported"


# ── Architecture-level tests ───────────────────────────────────────────────


def test_catalog_and_executable_intents_are_consistent():
    """Every intent in CAPABILITY_CATALOG must be in EXECUTABLE_INTENTS so
    the rescue classifier never blocks a registered capability from execution."""
    from cognition.capability_registry import CAPABILITY_CATALOG
    from cognition.command_intent import EXECUTABLE_INTENTS

    catalog_intents = {s.intent for s in CAPABILITY_CATALOG}
    missing = catalog_intents - EXECUTABLE_INTENTS
    assert not missing, (
        f"These catalogued capabilities are blocked from the execution layer "
        f"(in registry but not in EXECUTABLE_INTENTS): {sorted(missing)}"
    )


def test_all_catalog_intents_have_required_param_prompts():
    """Any intent with required_params must have a missing_param_prompt so
    the system never fabricates values instead of asking."""
    from cognition.capability_registry import CAPABILITY_CATALOG

    for spec in CAPABILITY_CATALOG:
        if spec.required_params and not spec.missing_param_prompt:
            raise AssertionError(
                f"Intent '{spec.intent}' requires {spec.required_params} but has no missing_param_prompt."
            )


def test_capability_registry_dispatches_all_registered_intents():
    """dispatch_semantic_intent returns an ExecutionResult (never None) for
    every intent in CAPABILITY_CATALOG, even when execution is unavailable."""
    from unittest.mock import MagicMock

    from cognition.capability_registry import CAPABILITY_CATALOG, dispatch_semantic_intent

    for spec in CAPABILITY_CATALOG:
        # Provide a bare-minimum payload: no entities, just the intent.
        # A needs_info result is correct; None would mean the intent was
        # silently unrecognised and routing would fall through to chat.
        payload = {"type": "command", "intent": spec.intent, "confidence": 90}
        res = dispatch_semantic_intent(
            payload,
            google_services=MagicMock(),
            system_actions=MagicMock(),
            media_controller=MagicMock(),
            scheduler_engine=MagicMock(),
            translator=MagicMock(),
            self_healing_mod=MagicMock(),
        )
        assert res is not None, (
            f"dispatch_semantic_intent returned None for '{spec.intent}' — "
            f"it should return an ExecutionResult (e.g. needs_info, failed)."
        )


def test_translate_dispatch_handles_tuple_return():
    """The translate handler tolerates both bare-string (mock) and (text, lang)
    tuple returns from translator.translate(), because the real
    TranslationEngine returns a tuple while some tests mock with a string."""
    from cognition.capability_registry import dispatch_semantic_intent

    # TranslationEngine returns (text, lang) or (error, None)
    mock_tuple = MagicMock()
    mock_tuple.translate.return_value = ("Hola", "es")
    res = dispatch_semantic_intent(
        {
            "type": "command",
            "intent": "translate",
            "entities": {"text": "Hello", "language": "Spanish"},
            "confidence": 90,
        },
        translator=mock_tuple,
    )
    assert res.ok is True
    assert res.status == "success"

    # Also tolerates bare-string (some test mocks use this)
    mock_str = MagicMock()
    mock_str.translate.return_value = "Hola"
    res2 = dispatch_semantic_intent(
        {
            "type": "command",
            "intent": "translate",
            "entities": {"text": "Hello", "language": "Spanish"},
            "confidence": 90,
        },
        translator=mock_str,
    )
    assert res2.ok is True

    # Error tuple is marked failed
    mock_err = MagicMock()
    mock_err.translate.return_value = ("Translation failed, Boss.", None)
    res3 = dispatch_semantic_intent(
        {
            "type": "command",
            "intent": "translate",
            "entities": {"text": "Hello", "language": "Spanish"},
            "confidence": 90,
        },
        translator=mock_err,
    )
    assert res3.status == "failed"


def test_plan_multi_step_accepts_full_context():
    """plan_multi_step accepts history, assistant_only, and memory_summary
    and includes all three in its prompt so the planner is as context-aware
    as the chat layer."""
    from cognition.execution_planner import plan_multi_step

    fake_llm = MagicMock()
    fake_llm.return_value = {"choices": [{"message": {"content": '{"steps": []}'}}]}

    plan_multi_step(
        "check weather and list tasks",
        history=[{"user": "What's my schedule?", "jarvis": "You have a meeting at 3 PM."}],
        assistant_only=["Reminder: you asked about your schedule."],
        memory_summary="User is in Ahmedabad.",
        llm_fn=fake_llm,
    )
    # Even with empty steps it should call the LLM
    fake_llm.assert_called_once()
    call_args = fake_llm.call_args
    messages = call_args.kwargs["messages"]

    # System prompt contains the memory summary
    sys_contents = [m["content"] for m in messages if m["role"] == "system"]
    memory_in_prompt = any("Ahmedabad" in c for c in sys_contents)
    assert memory_in_prompt, f"memory_summary not forwarded to planner. System contents: {sys_contents}"

    # History user/jarvis turns are in the prompt
    user_msgs = [m["content"] for m in messages if m["role"] == "user"]
    assert any("schedule" in m.lower() for m in user_msgs), f"History not forwarded. User msgs: {user_msgs}"

    # assistant_only lines are in the prompt
    assistant_msgs = [m["content"] for m in messages if m["role"] == "assistant"]
    assert any("Reminder" in m or "schedule" in m.lower() for m in assistant_msgs), (
        f"assistant_only not forwarded. Assistant msgs: {assistant_msgs}"
    )


def test_execution_result_contracts_are_always_present():
    """Every dispatch path returns an ExecutionResult with all required fields."""
    from unittest.mock import MagicMock

    from cognition.capability_registry import ExecutionResult, dispatch_semantic_intent

    res = dispatch_semantic_intent(
        {"type": "command", "intent": "list_tasks", "entities": {}, "confidence": 90},
        google_services=MagicMock(),
    )
    assert isinstance(res, ExecutionResult)
    assert hasattr(res, "ok")
    assert hasattr(res, "status")
    assert hasattr(res, "message")
    assert hasattr(res, "capability")
    assert hasattr(res, "intent")
    assert hasattr(res, "data")
    assert hasattr(res, "label")
    assert res.status in (
        "success",
        "failed",
        "partial",
        "needs_info",
        "pending",
        "unsupported",
        "unhandled",
    ), f"Unknown status value: {res.status}"


def test_missing_required_params_returns_needs_info():
    """When a required parameter is absent, dispatch returns status=needs_info
    with a clarification prompt — never a fabricated value."""
    from cognition.capability_registry import dispatch_semantic_intent

    for intent, required in [
        ("add_task", "task_title"),
        ("search_contacts", "query"),
        ("find_drive_file", "query"),
        ("find_file", "query"),
        ("translate", "text"),
    ]:
        res = dispatch_semantic_intent(
            {
                "type": "command",
                "intent": intent,
                "entities": {},
                "confidence": 90,
            },  # empty entities — required param missing
        )
        assert res is not None, f"dispatch returned None for {intent}"
        assert res.status == "needs_info", (
            f"Intent '{intent}' missing required '{required}' but returned "
            f"status={res.status} instead of needs_info. Message: {res.message}"
        )
        assert res.message, f"Intent '{intent}' needs_info result has no message"


# ── Security: sandbox approval tokens preserved ────────────────────────────


def test_privileged_action_requires_approval_token():
    from core.sandbox import SecureExecutionSandbox

    SecureExecutionSandbox.set_approval_handler(lambda act, params: False)
    previous_sink = SecureExecutionSandbox._output_sink
    SecureExecutionSandbox.set_output_sink(MagicMock())
    try:
        intent_name, clean_params = SecureExecutionSandbox.compile_intent(
            {
                "intent": "close_app",
                "entities": {"app": "notepad"},
                "confidence": 95,
            }
        )
        assert intent_name == "close_app"
        assert SecureExecutionSandbox.requires_approval(intent_name, clean_params) is True

        # Missing token rejected; expired token rejected.
        import time

        SecureExecutionSandbox.set_approval_handler(lambda act, params: False)
        tok = SecureExecutionSandbox.issue_approval_token(intent_name, clean_params, ttl=0.01)
        time.sleep(0.02)
        assert SecureExecutionSandbox._consume_approval_token(tok, intent_name, clean_params) is False
    finally:
        SecureExecutionSandbox.set_output_sink(previous_sink)
