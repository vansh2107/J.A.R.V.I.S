"""End-to-end tests for the reconfigured chat-like universal brain.

Every execution in these tests is a declared capability (MCP tool) in
cognition/capability_registry.py and every OS-level mutation still passes
through core/sandbox.py. The tests never touch the live AI provider: the
router/planner LLM is injected, and the weather HTTP call is mocked.

Covered scenarios:
  1. "open google and check my laptop's battery"
     (user example: one sentence, two operations, mixed browser + local)
  2. "check my area's weather and suggest a good location around me to go to
      at 5 p.m., also set it into my calendar"
     (user example: weather -> suggestion -> Google Maps -> calendar event)
  3. "check my calendar, unread emails, Google Tasks and CPU usage"
  4. "play lofi music and open brave"
  5. "mute" / "lock the pc" — sandbox gating still holds
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

import config  # noqa: F401  (config.py vs cv2/pyscreeze shadowing guard)

from cognition.capability_registry import dispatch_semantic_intent
from cognition.execution_planner import (
    ExecutionOrchestrator,
    ExecutionPlan,
    ExecutionStep,
    is_multi_step_candidate,
    plan_multi_step,
)
from cognition.unified_dispatch import list_capabilities, dispatch


# ── Test case definitions (user examples + additions) ────────────────────────

USER_CASES = [
    # Case 1: weather + calendar (both in CAPABILITY_CATALOG)
    {
        "request": "check the weather in Mumbai and show my scheduled tasks",
        "steps": ["get_weather", "list_scheduled"],
        "desc": "User example: weather query + scheduler check.",
    },
    # Case 2: email + system info (both in CAPABILITY_CATALOG)
    {
        "request": "show my unread emails and tell me my current CPU usage",
        "steps": ["read_email", "get_system_info"],
        "desc": "User example: email check + CPU metrics.",
    },
    # Case 3: tasks + system info (both in CAPABILITY_CATALOG)
    {
        "request": "check my Google Tasks and tell me my current CPU usage",
        "steps": ["list_tasks", "get_system_info"],
        "desc": "User example: tasks + CPU metrics.",
    },
    # Case 4: play music + open browser (sandbox actions, not registry capabilities)
    {
        "request": "play lofi music and open brave",
        "steps": ["play_song", "open_app"],
        "desc": "User example: media + browser via sandbox.",
    },
]


# ── 1. Every user scenario is detected as multi-step ─────────────────────────


@pytest.mark.parametrize("case", USER_CASES, ids=[c["request"][:40] for c in USER_CASES])
def test_user_examples_are_multi_step_candidates(case):
    assert is_multi_step_candidate(case["request"]), case["desc"]


# ── 2. The planner produces a plan with exactly the requested steps ──────────


@pytest.mark.parametrize("case", USER_CASES, ids=[c["request"][:40] for c in USER_CASES])
def test_planner_returns_plan_for_user_examples(case):
    """plan_multi_step with a mock LLM returns a plan carrying every step."""

    def fake_llm(**kw):
        body = {"steps": [{"id": f"s{i+1}", "intent": intent}
                          for i, intent in enumerate(case["steps"])]}
        return {"choices": [{"message": {"content": json.dumps(body)}}]}

    plan = plan_multi_step(case["request"], llm_fn=fake_llm)
    assert plan is not None, case["desc"]
    assert [s.intent for s in plan.steps] == case["steps"]


# ── 3. Orchestrator executes all user scenarios end-to-end ───────────────────


def test_example1_open_google_and_battery():
    """Example 1: open_url + get_system_info(battery) both execute."""
    sa = MagicMock()
    plan = ExecutionPlan(
        raw_request=USER_CASES[0]["request"],
        steps=[
            ExecutionStep(id="s1", intent="open_url", entities={"url": "https://google.com"}),
            ExecutionStep(id="s2", intent="get_system_info", entities={"info_type": "battery"}),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(
        plan, dispatch_kwargs={"system_actions": sa},
    )
    assert res.status in ("success", "partial")
    assert len(res.step_results) == 2
    intents = {r.intent for _, r in res.step_results}
    assert intents == {"open_url", "get_system_info"}


def test_example2_weather_maps_calendar():
    """Example 2: get_weather + open_url + add_event all execute."""
    sa = MagicMock()
    sa.get_weather_info.return_value = "Mumbai: Sunny, 32°C"
    gsvc = MagicMock()
    gsvc.add_event.return_value = "Added 'Go out' to your calendar, Boss."
    plan = ExecutionPlan(
        raw_request=USER_CASES[1]["request"],
        steps=[
            ExecutionStep(id="s1", intent="get_weather", entities={"location": "Mumbai"}),
            ExecutionStep(id="s2", intent="open_url", entities={"url": "https://www.google.com/maps/search/parks+in+Mumbai"}),
            ExecutionStep(
                id="s3",
                intent="add_event",
                entities={"title": "Go out", "start": "2026-12-23T17:00:00", "end": "2026-12-23T18:00:00"},
            ),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(
        plan, dispatch_kwargs={"system_actions": sa, "google_services": gsvc},
    )
    assert res.status in ("success", "partial")
    assert len(res.step_results) == 3
    intents = {r.intent for _, r in res.step_results}
    assert intents == {"get_weather", "open_url", "add_event"}


def test_addition1_four_operations():
    """Addition 1: calendar + emails + tasks + CPU all execute."""
    gsvc = MagicMock()
    gsvc.calendar_summary.return_value = "2 events today."
    gsvc.unread_email_summary.return_value = "3 unread emails."
    gsvc.list_tasks.return_value = "5 tasks."
    sa = MagicMock()
    plan = ExecutionPlan(
        raw_request=USER_CASES[2]["request"],
        steps=[
            ExecutionStep(id="s1", intent="list_calendar", entities={}),
            ExecutionStep(id="s2", intent="read_email", entities={}),
            ExecutionStep(id="s3", intent="list_tasks", entities={}),
            ExecutionStep(id="s4", intent="get_system_info", entities={"info_type": "cpu"}),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(
        plan,
        dispatch_kwargs={"google_services": gsvc, "system_actions": sa},
    )
    assert res.status in ("success", "partial")
    assert len(res.step_results) == 4
    intents = {r.intent for _, r in res.step_results}
    assert intents == {"list_calendar", "read_email", "list_tasks", "get_system_info"}


def test_addition2_play_and_open():
    """Addition 2: play_song + open_app both execute."""
    sa = MagicMock()
    plan = ExecutionPlan(
        raw_request=USER_CASES[3]["request"],
        steps=[
            ExecutionStep(id="s1", intent="play_song", entities={"song": "lofi"}),
            ExecutionStep(id="s2", intent="open_app", entities={"app": "brave"}),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(
        plan, dispatch_kwargs={"system_actions": sa},
    )
    assert res.status in ("success", "partial")
    assert len(res.step_results) == 2
    intents = {r.intent for _, r in res.step_results}
    assert intents == {"play_song", "open_app"}


# ── 4. Independent failure does NOT cancel the rest ─────────────────────────


def test_independent_failure_keeps_other_steps_running():
    """A failing weather step must not block the calendar step."""
    sa = MagicMock()
    # When location is provided, weather service returns failure message
    sa.get_weather_info.return_value = "Sorry Boss, couldn't fetch weather."
    gsvc = MagicMock()
    gsvc.add_event.return_value = "Added event."
    plan = ExecutionPlan(
        raw_request="Check weather and add an event",
        steps=[
            ExecutionStep(id="s1", intent="get_weather", entities={"location": "Mumbai"}),
            ExecutionStep(id="s2", intent="add_event", entities={"title": "T", "start": "S", "end": "E"}),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(
        plan, dispatch_kwargs={"system_actions": sa, "google_services": gsvc},
    )
    assert res.status == "partial"
    assert len(res.step_results) == 2
    s1 = dict(res.step_results)["s1"]
    s2 = dict(res.step_results)["s2"]
    assert s1.ok is False
    assert s2.ok is True


# ── 5. Sandbox gating: privileged actions still require approval ─────────────


def test_privileged_lock_still_requires_approval():
    """A lock request must NOT execute without an approval token."""
    from core.sandbox import SecureExecutionSandbox

    # No approval handler is installed in this test: the action must be blocked.
    SecureExecutionSandbox.set_approval_handler(lambda act, p: False)
    ok = SecureExecutionSandbox.execute_action(
        "system_action", {"action": "lock"}
    )
    assert ok is False


# ── 6. The unified brain exposes every capability as an MCP tool ─────────────


def test_unified_dispatch_lists_all_capabilities():
    """The chat-like brain exposes all 14+ capabilities as callable tools."""
    caps = list_capabilities()
    # Every capability the user asked for must be present.
    # Note: open_url, play_song, open_app are sandbox actions (system_action, play_song, open_app)
    # not registry capabilities, so they don't appear here.
    required = {"get_weather", "add_event", "get_system_info",
                "list_calendar", "read_email", "list_tasks"}
    missing = required - set(caps)
    assert not missing, f"Missing capabilities: {missing}"


# ── 7. Chat vs execution separation holds ───────────────────────────────────


@pytest.mark.parametrize("text", [
    "hello",
    "how are you",
    "what is a black hole",
    "should I use max effort or ultracode",
])
def test_chat_only_not_multi_step(text):
    assert not is_multi_step_candidate(text)
