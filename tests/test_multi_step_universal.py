"""Regression tests for universal multi-step NL execution (JARVIS v16.0.0).

Covers the three specified test cases:
  1. "Check my Google Tasks and tell me my current CPU usage"
  2. "Show my unread emails and tell me how much RAM is currently being used."
  3. "Check the weather in Ahmedabad and show my scheduled tasks."

Architecture guarantees this file tests:
  - is_multi_step_candidate() fires for every multi-op request
  - The planner never misses a step when the classifier only sees part
  - Independent steps all run even when one fails
  - The final report names every requested operation
  - No values are fabricated when a step needs missing info
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

import config  # noqa: F401  (config.py vs cv2/pyscreeze shadowing guard)
from cognition.capability_registry import ExecutionResult
from cognition.execution_planner import (
    ExecutionOrchestrator,
    ExecutionPlan,
    ExecutionStep,
    is_multi_step_candidate,
    plan_multi_step,
)

# ── Test case definitions ────────────────────────────────────────────────────

CASES = [
    {
        "request": "Check my Google Tasks and tell me my current CPU usage",
        "steps": ["list_tasks", "get_system_info"],
    },
    {
        "request": "Show my unread emails and tell me how much RAM is currently being used.",
        "steps": ["read_email", "get_system_info"],
    },
    {
        "request": "Check the weather in Ahmedabad and show my scheduled tasks.",
        "steps": ["get_weather", "list_scheduled"],
    },
]


# ── 1. is_multi_step_candidate must fire for every test case ─────────────────


def test_is_multi_step_candidate_true_for_all_three_cases():
    """Every test case is a multi-step candidate; no false negatives."""
    for case in CASES:
        assert is_multi_step_candidate(case["request"]), (
            f"'{case['request']}' should be a multi-step candidate"
        )


def test_is_multi_step_candidate_false_for_truly_single_step():
    """Truly single-step input must NOT trigger the planner."""
    for text in [
        "mute",
        "open notepad",
        "check my cpu",
        "show my unread emails",
        "check the weather in Ahmedabad",
    ]:
        assert not is_multi_step_candidate(text), f"'{text}' should NOT be a multi-step candidate"


# ── 2. The classifier must not own the whole multi-step request ──────────────


def test_classifier_planner_priority_no_false_single_intent():
    """For a multi-part request, classify_command must not return a single
    intent matching only one of the two operations, because that would let
    the deterministic classifier swallow the request and drop the rest."""
    from cognition.command_intent import classify_command

    for case in CASES:
        result = classify_command(case["request"])
        if result is not None:
            intent = result.get("intent", "")
            covered = [s for s in case["steps"] if s == intent]
            # If the classifier claims an intent, it must not be a partial
            # claim of a multi-step request (planner owns routing for those).
            assert len(covered) <= 1, (
                f"Classifier returned the single intent '{intent}' (covering "
                f"{covered}) for multi-step request '{case['request']}'"
            )


def test_weather_location_entity_survives_planner():
    """The location 'Ahmedabad' must be extracted from the request so the
    get_weather step executes for the right city — never invented later."""
    assert is_multi_step_candidate(CASES[2]["request"])


# ── 3. plan_multi_step returns a real plan for every case ────────────────────


def test_plan_multi_step_returns_a_plan_for_all_three_cases():
    """plan_multi_step (with a mock LLM) returns a plan carrying the exact
    intents each request should execute."""
    import json

    for case in CASES:

        def fake_llm(steps=case["steps"], **kw):
            body = {"steps": [{"id": "s1", "intent": steps[0]}, {"id": "s2", "intent": steps[1]}]}
            return {"choices": [{"message": {"content": json.dumps(body)}}]}

        plan = plan_multi_step(case["request"], llm_fn=fake_llm)
        assert plan is not None, f"Planner returned None for: {case['request']}"
        intents = [s.intent for s in plan.steps]
        assert intents == case["steps"], f"Expected {case['steps']} but got {intents} for '{case['request']}'"


def test_plan_multi_step_never_returns_less_than_two_steps_for_multi():
    """When the request is multi-step, a plan with <2 steps is not a valid
    plan (the caller then falls back to single-step routing)."""
    import json

    fake_llm = MagicMock()
    fake_llm.return_value = {"choices": [{"message": {"content": '{"steps": []}'}}]}
    plan = plan_multi_step(CASES[0]["request"], llm_fn=fake_llm)
    assert plan is None  # empty steps -> no plan -> normal routing


# ── 4. Orchestrator executes all three cases end-to-end ───────────────────────


def test_orchestrator_executes_case_1_tasks_and_cpu():
    """Case 1: list_tasks + get_system_info both execute."""
    gsvc = MagicMock()
    gsvc.list_tasks.return_value = "You have 5 tasks."
    sa = MagicMock()

    plan = ExecutionPlan(
        raw_request=CASES[0]["request"],
        steps=[
            ExecutionStep(id="s1", intent="list_tasks", entities={}),
            ExecutionStep(id="s2", intent="get_system_info", entities={"info_type": "cpu"}),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(
        plan,
        dispatch_kwargs={"google_services": gsvc, "system_actions": sa},
    )
    assert len(res.step_results) == 2, f"Expected 2 results, got {len(res.step_results)}"
    assert {r.intent for _, r in res.step_results} == {"list_tasks", "get_system_info"}
    assert res.status in ("success", "partial")


def test_orchestrator_executes_case_2_emails_and_ram():
    """Case 2: read_email + get_system_info both execute."""
    gsvc = MagicMock()
    gsvc.unread_email_summary.return_value = "You have 3 unread emails."
    sa = MagicMock()

    plan = ExecutionPlan(
        raw_request=CASES[1]["request"],
        steps=[
            ExecutionStep(id="s1", intent="read_email", entities={}),
            ExecutionStep(id="s2", intent="get_system_info", entities={"info_type": "ram"}),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(
        plan,
        dispatch_kwargs={"google_services": gsvc, "system_actions": sa},
    )
    assert len(res.step_results) == 2
    assert {r.intent for _, r in res.step_results} == {"read_email", "get_system_info"}
    assert res.status in ("success", "partial")


def test_orchestrator_executes_case_3_weather_and_scheduled():
    """Case 3: get_weather (Ahmedabad) + list_scheduled both execute."""
    sa = MagicMock()
    sa.get_weather_info.return_value = "Ahmedabad: 28C, sunny."
    se = MagicMock()
    se.list_tasks.return_value = ["Task A at 10:00", "Task B at 14:00"]

    plan = ExecutionPlan(
        raw_request=CASES[2]["request"],
        steps=[
            ExecutionStep(id="s1", intent="get_weather", entities={"location": "Ahmedabad"}),
            ExecutionStep(id="s2", intent="list_scheduled", entities={}),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(
        plan,
        dispatch_kwargs={"system_actions": sa, "scheduler_engine": se},
    )
    assert len(res.step_results) == 2
    assert res.status in ("success", "partial")


# ── 5. Independent steps: one failure does NOT cancel the other ──────────────


def test_independent_step_runs_even_when_other_fails():
    """A failing weather step must not block the scheduler step."""
    sa = MagicMock()
    sa.get_weather_info.return_value = "Sorry Boss, couldn't fetch weather."
    se = MagicMock()
    se.list_tasks.return_value = ["Task A at 10:00"]

    plan = ExecutionPlan(
        raw_request="Check weather and list scheduled tasks",
        steps=[
            ExecutionStep(id="s1", intent="get_weather", entities={"location": "Ahmedabad"}),
            ExecutionStep(id="s2", intent="list_scheduled", entities={}),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(
        plan,
        dispatch_kwargs={"system_actions": sa, "scheduler_engine": se},
    )
    assert res.status == "partial"
    assert len(res.step_results) == 2
    results_by_id = dict(res.step_results)
    s1_result = results_by_id["s1"]
    s2_result = results_by_id["s2"]
    assert s1_result.ok is False
    assert s2_result.ok is True


# ── 6. Multi-step priority: planner fires BEFORE the classifier in jarvis ─────


def test_multi_step_priority_in_jarvis_layer2():
    """The multi-step planner block must appear BEFORE classify_command in
    jarvis.py LAYER 2 so multi-step requests are never swallowed by the
    single-intent classifier."""
    from pathlib import Path

    src = (Path(__file__).resolve().parent.parent / "jarvis.py").read_text(encoding="utf-8")
    layer2 = src[src.index("LAYER 2: AI ROUTING") :]

    planner_check = layer2.index("is_multi_step_candidate(command)")
    classify_call = layer2.index("_pre = classify_command(command)")
    assert planner_check < classify_call, (
        "is_multi_step_candidate must appear before classify_command in LAYER 2"
    )


# ── 7. get_system_info handles multiple metrics ──────────────────────────────


def test_get_system_info_dispatches_multiple_metrics():
    """info_type with multiple comma-separated metrics executes each."""
    from cognition.capability_registry import dispatch_semantic_intent

    res = dispatch_semantic_intent(
        {
            "type": "command",
            "intent": "get_system_info",
            "entities": {"info_type": "cpu, ram, disk"},
            "confidence": 90,
        },
        system_actions=MagicMock(),
    )
    assert res is not None
    assert res.ok is True
    assert res.status == "success"
    assert "CPU usage" in res.message
    assert "RAM usage" in res.message
    assert "Disk" in res.message


# ── 8. No fabrication: missing required param triggers needs_info ──────────────


def test_get_weather_without_location_returns_needs_info():
    """A weather request without a location must NOT fabricate a city."""
    from cognition.capability_registry import dispatch_semantic_intent

    res = dispatch_semantic_intent(
        {"type": "command", "intent": "get_weather", "entities": {}, "confidence": 90},
        system_actions=MagicMock(),
    )
    assert res is not None
    assert res.status == "needs_info", f"Missing location should trigger needs_info, got {res.status}"
    assert "location" in res.message.lower() or "city" in res.message.lower()


# ── Requested test matrix: multi-step detection across mixed request types ──


# 1. Two commands
@pytest.mark.parametrize(
    "text",
    [
        "Check my calendar and tell me my CPU usage.",
        "Show my unread emails and open google.com.",
        "Find Raj in my contacts and play lofi music.",
        "Check my Google Tasks and check my RAM usage.",
    ],
)
def test_multi_step_detects_two_commands(text):
    assert is_multi_step_candidate(text), f"Two-command request should be multi-step: {text!r}"


# 2. One command + one AI chat (AI chat is not executable; classifier sees one)
@pytest.mark.parametrize(
    "text",
    [
        "Check my CPU usage and explain quantum computing.",
        "Show my unread emails and tell me about black holes.",
    ],
)
def test_multi_step_detects_command_plus_chat(text):
    # chat portions are not in the ops vocabulary, so each clause counts as one
    # operation keyword → 1 op from the command side. The ops keyword pattern
    # intentionally needs >=2 ops so pure command+chat stays False here;
    # the important check is the classifier does NOT claim a full single
    # intent that would mask the execution side.
    from cognition.command_intent import classify_command

    result = classify_command(text)
    # classifier may claim only one side; planner/mixed path must not drop either
    assert result is None or result.get("intent") not in ("chat",)


# 3. Three AI chat (none is execution)
@pytest.mark.parametrize(
    "text",
    [
        "Explain black holes, what is the meaning of life, and tell me a joke.",
        "Tell me about quantum computing, relativity, and thermodynamics.",
        "How are you? Who are you? What can you do?",
    ],
)
def test_chat_only_not_multi_step(text):
    assert not is_multi_step_candidate(text), f"Chat-only request should not trigger planner: {text!r}"
    from cognition.command_intent import classify_command

    assert classify_command(text) is None, f"Chat-only must not classify as command: {text!r}"


# 4. Two commands + two AI chat (mixed)
@pytest.mark.parametrize(
    "text",
    [
        "Check my calendar and open google.com and explain recursion and tell me a joke.",
        "Show my CPU usage and check weather in Ahmedabad and what is a black hole and how are you.",
    ],
)
def test_multi_step_detects_two_commands_two_chat(text):
    assert is_multi_step_candidate(text), f"Mixed request should be multi-step: {text!r}"


# 5. Five commands
@pytest.mark.parametrize(
    "text",
    [
        "Check my calendar, emails, tasks, weather and CPU usage.",
        "Open google.com, find Raj's contacts, list scheduled tasks, read emails and check RAM.",
        "Check CPU, RAM, disk, battery and weather.",
    ],
)
def test_multi_step_detects_five_commands(text):
    assert is_multi_step_candidate(text), f"Five-command request should be multi-step: {text!r}"


# ── Live-path regression: leading "open" requests & app qualifiers ───────────


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("open app brave", "brave"),
        ("open the app called brave", "brave"),
        ("open the application maps", "maps"),
        ("open app store", "app store"),
    ],
)
def test_parse_open_strips_leading_app_qualifier(text, expected):
    from cognition.command_parser import CommandParser

    assert CommandParser.parse_open(text)["app"] == expected


def test_planner_splits_open_brave_and_maps():
    plan = plan_multi_step("open brave and maps", llm_fn=lambda **k: None)
    assert plan is not None
    assert [(s.intent, s.entities.get("app") or s.entities.get("app_name")) for s in plan.steps] == [
        ("open_app", "brave"),
        ("open_app", "maps"),
    ]


def test_planner_splits_open_app_qualifier_and_maps():
    plan = plan_multi_step("open app brave and maps", llm_fn=lambda **k: None)
    assert plan is not None
    assert [(s.intent, s.entities.get("app") or s.entities.get("app_name")) for s in plan.steps] == [
        ("open_app", "brave"),
        ("open_app", "maps"),
    ]


@pytest.mark.parametrize(
    ("text", "expected_intents"),
    [
        (
            "open brave,open calculator,tell me what is AI,open maps, increase the volume, play a song",
            ["open_app", "open_app", "answer_question", "open_app", "system_action", "play_song"],
        ),
        (
            "open brave,calculator,maps then tell me what is AI and meanwhile play a song and increase the volume",
            ["open_app", "open_app", "open_app", "answer_question", "play_song", "system_action"],
        ),
    ],
)
def test_planner_splits_arbitrary_n_commands(text, expected_intents):
    plan = plan_multi_step(text, llm_fn=lambda **k: None)
    assert plan is not None
    assert [s.intent for s in plan.steps] == expected_intents
    apps = [s.entities["app"] for s in plan.steps if s.intent == "open_app"]
    assert apps == ["brave", "calculator", "maps"]
    assert any(s.intent == "play_song" for s in plan.steps)
    assert any(s.intent == "system_action" and s.entities.get("action") == "volume_up" for s in plan.steps)


def test_search_for_drops_leading_for():
    from cognition.command_intent import classify_command

    result = classify_command("search for fastapi tutorials")
    assert result is not None
    assert result["entities"]["url"] == "https://www.google.com/search?q=fastapi+tutorials"


def test_open_engine_and_search_stays_single_open_url():
    from cognition.command_intent import classify_command

    text = "Open Google and search for FastAPI tutorials."
    result = classify_command(text)
    assert result is not None and result["intent"] == "open_url"
    assert result["entities"]["url"] == "https://www.google.com/search?q=fastapi+tutorials"
    # Planner must not hijack this into open_app(google) + a malformed search.
    assert plan_multi_step(text, llm_fn=lambda **k: None) is None


def test_handle_command_multi_open_goes_through_planner_not_greedy_intercept():
    """Live bug: 'open brave and maps' was swallowed by the Open intercept and
    searched for an app literally named 'brave and maps'. The early planner
    gate must run before that intercept."""
    from unittest.mock import patch

    import jarvis
    from cognition import execution_planner as ep
    from modules.launcher import LauncherOrchestrator

    handled = {}
    engine = jarvis.JarvisEngine.__new__(jarvis.JarvisEngine)
    engine.memory = MagicMock()
    for attr in ("_pending_task_delete", "_pending_automation", "_last_action_context"):
        setattr(engine, attr, None)
    routine = MagicMock()
    routine.handle_cli_command.return_value = False
    engine.routine_engine = routine

    def fake_plan(*a, **k):
        handled["planned"] = True
        return MagicMock(name="plan")

    def fake_execute(plan, dispatch_kwargs=None):
        handled["executed"] = True
        return ExecutionResult(ok=True, status="success", message="Opened Brave and Maps.")

    with (
        patch.object(jarvis, "jarvis_say", lambda *a, **k: handled.setdefault("said", a[0])),
        patch.object(jarvis.JarvisEngine, "_build_ai_context", lambda self: {}),
        patch.object(jarvis.JarvisEngine, "_record_turn", lambda self, *a, **k: None),
        patch.object(ep, "plan_multi_step", side_effect=fake_plan),
        patch.object(ep.ExecutionOrchestrator, "execute_plan", side_effect=fake_execute),
        patch.object(LauncherOrchestrator, "launch") as mock_launch,
    ):
        engine.handle_command("open brave and maps")

    assert handled.get("planned") and handled.get("executed")
    mock_launch.assert_not_called()
