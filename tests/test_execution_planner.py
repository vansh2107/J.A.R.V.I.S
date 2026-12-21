"""Tests for safe multi-step ExecutionPlanner & ExecutionOrchestrator."""

from __future__ import annotations

from unittest.mock import MagicMock

from cognition.execution_planner import (
    ExecutionOrchestrator,
    ExecutionPlan,
    ExecutionStep,
    is_multi_step_candidate,
    resolve_bindings,
)


def test_is_multi_step_candidate_keeps_single_step_on_fast_path() -> None:
    assert is_multi_step_candidate("mute") is False
    assert is_multi_step_candidate("open notepad") is False
    assert is_multi_step_candidate("show my google tasks") is False
    assert is_multi_step_candidate("find Raj's email and add a task for it") is True
    assert is_multi_step_candidate("check my calendar then check my unread emails") is True


def test_multi_step_plan_executes_and_passes_outputs_to_later_step() -> None:
    gsvc = MagicMock()
    gsvc.search_contacts.return_value = "raj@example.com"
    gsvc.add_task.return_value = "Added task 'Follow up with raj@example.com', Boss."

    plan = ExecutionPlan(
        raw_request="find Raj's email and add a task to follow up",
        steps=[
            ExecutionStep(id="s1", intent="search_contacts", entities={"query": "Raj"}),
            ExecutionStep(
                id="s2",
                intent="add_task",
                depends_on=("s1",),
                input_bindings={"task_title": "$s1.message"},
            ),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(plan, dispatch_kwargs={"google_services": gsvc})
    assert res.ok is True
    assert res.status == "success"
    assert len(res.step_results) == 2
    gsvc.add_task.assert_called_once_with("raj@example.com", due=None)


def test_failed_prerequisite_stops_dependent_step() -> None:
    gsvc = MagicMock()
    gsvc.search_contacts.return_value = "Sorry Boss, I couldn't reach your contacts."

    plan = ExecutionPlan(
        raw_request="find Raj and add a task",
        steps=[
            ExecutionStep(id="s1", intent="search_contacts", entities={"query": "Raj"}),
            ExecutionStep(
                id="s2",
                intent="add_task",
                depends_on=("s1",),
                input_bindings={"task_title": "$s1.message"},
            ),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(plan, dispatch_kwargs={"google_services": gsvc})
    assert res.ok is False
    assert res.status == "failed"
    assert len(res.step_results) == 1
    gsvc.add_task.assert_not_called()


def test_partial_completion_when_second_step_fails() -> None:
    gsvc = MagicMock()
    gsvc.calendar_summary.return_value = "1 meeting at 3 PM."
    gsvc.list_tasks.return_value = "Sorry Boss, your tasks needs a fresh Google sign-in."

    plan = ExecutionPlan(
        raw_request="check calendar and check tasks",
        steps=[
            ExecutionStep(id="s1", intent="list_calendar"),
            ExecutionStep(id="s2", intent="list_tasks"),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(plan, dispatch_kwargs={"google_services": gsvc})
    assert res.ok is False
    assert res.status == "partial"
    assert len(res.step_results) == 2
    assert res.step_results[0][1].ok is True
    assert res.step_results[1][1].ok is False


def test_confirmation_required_step_halts_as_pending() -> None:
    gsvc = MagicMock()
    plan = ExecutionPlan(
        raw_request="add task requiring confirmation",
        steps=[
            ExecutionStep(
                id="s1",
                intent="add_task",
                entities={"task_title": "Send invoice"},
                requires_confirmation=True,
            ),
        ],
    )
    res = ExecutionOrchestrator.execute_plan(plan, dispatch_kwargs={"google_services": gsvc})
    assert res.ok is False
    assert res.status == "pending"
    gsvc.add_task.assert_not_called()


def test_unsupported_step_is_reported_honestly() -> None:
    plan = ExecutionPlan(
        raw_request="do unsupported magic",
        steps=[ExecutionStep(id="s1", intent="nonexistent_magic_tool")],
    )
    res = ExecutionOrchestrator.execute_plan(plan)
    assert res.ok is False
    assert res.status == "failed"
    assert res.step_results[0][1].status == "unsupported"


def test_resolve_bindings_reports_unresolved_without_fabricating() -> None:
    resolved, unresolved = resolve_bindings(
        {},
        {"task_title": "$missing.message"},
        {},
    )
    assert "task_title" not in resolved
    assert unresolved == ["task_title"]


def test_plan_multi_step_skips_single_step_without_calling_llm() -> None:
    from cognition.execution_planner import plan_multi_step

    llm = MagicMock()
    assert plan_multi_step("open notepad", llm_fn=llm) is None
    llm.assert_not_called()


def test_plan_multi_step_builds_and_executes_end_to_end() -> None:
    import json

    from cognition.execution_planner import plan_multi_step

    def fake_llm(**_kw):
        body = {
            "steps": [
                {"id": "s1", "intent": "search_contacts", "entities": {"query": "Raj"}},
                {
                    "id": "s2",
                    "intent": "add_task",
                    "depends_on": ["s1"],
                    "input_bindings": {"task_title": "$s1.message"},
                },
            ]
        }
        return {"choices": [{"message": {"content": json.dumps(body)}}]}

    gsvc = MagicMock()
    gsvc.search_contacts.return_value = "raj@example.com"
    gsvc.add_task.return_value = "Added task 'raj@example.com', Boss."

    plan = plan_multi_step("find Raj's email and add a task for it", llm_fn=fake_llm)
    assert plan is not None
    assert len(plan.steps) == 2

    res = ExecutionOrchestrator.execute_plan(plan, dispatch_kwargs={"google_services": gsvc})
    assert res.ok is True
    assert res.status == "success"
    gsvc.search_contacts.assert_called_once_with("Raj")
    gsvc.add_task.assert_called_once_with("raj@example.com", due=None)
