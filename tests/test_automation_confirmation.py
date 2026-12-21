"""Tests for the automation workflow human-confirmation channel.

The confirmation gate halts workflows that require a human "yes" and queues
them in AutomationManager.pending_confirmations. These tests verify the queue
is populated on halt, that confirm/dismiss resolve it, and that confirm
re-checks eligibility and actually executes. All execution is mocked — no real
workflow steps run.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from automation.manager import AutomationManager
from automation.workflows import Workflow


def _workflow(requires_confirmation: bool = True) -> Workflow:
    return Workflow(
        id="wf-test",
        name="Test Workflow",
        description="Does nothing real",
        steps=[],
        triggers=[],
        requires_confirmation=requires_confirmation,
    )


@pytest.fixture
def manager():
    # Subscribe to the real bus in __init__; that's harmless for these tests.
    return AutomationManager()


def test_pending_queue_populated_on_halt(manager):
    wf = _workflow(requires_confirmation=True)
    manager.planner.plan_execution = MagicMock(return_value=(True, "ok"))
    # Drive the gate directly by calling _orchestrate_workflow with mocks
    manager.executor = MagicMock()
    manager.planner.mark_triggered = MagicMock()
    manager._orchestrate_workflow(wf)
    assert "wf-test" in manager.pending_confirmations


def test_confirm_runs_workflow_and_clears_queue(manager):
    wf = _workflow(requires_confirmation=True)
    manager.pending_confirmations[wf.id] = wf
    manager.planner.plan_execution = MagicMock(return_value=(True, "ok"))
    manager.planner.mark_started = MagicMock()
    manager.planner.mark_completed = MagicMock()
    manager.executor.execute_workflow = MagicMock(return_value=(True, []))

    ok, msg = manager.confirm_workflow(wf.id)
    assert ok is True
    assert "Running" in msg
    manager.executor.execute_workflow.assert_called_once_with(wf)
    assert wf.id not in manager.pending_confirmations


def test_confirm_unknown_id_is_honest(manager):
    ok, msg = manager.confirm_workflow("nope")
    assert ok is False
    assert "no pending confirmation" in msg.lower()


def test_confirm_respects_cooldown_ineligibility(manager):
    wf = _workflow(requires_confirmation=True)
    manager.pending_confirmations[wf.id] = wf
    manager.planner.plan_execution = MagicMock(return_value=(False, "on cooldown"))
    ok, msg = manager.confirm_workflow(wf.id)
    assert ok is False
    assert "can't run" in msg
    # Queued entry is consumed either way — no double-confirm.
    assert wf.id not in manager.pending_confirmations


def test_confirm_failure_reports_honestly(manager):
    wf = _workflow(requires_confirmation=True)
    manager.pending_confirmations[wf.id] = wf
    manager.planner.plan_execution = MagicMock(return_value=(True, "ok"))
    manager.planner.mark_started = MagicMock()
    manager.planner.mark_completed = MagicMock()
    manager.executor.execute_workflow = MagicMock(return_value=(False, ["step failed"]))
    ok, msg = manager.confirm_workflow(wf.id)
    assert ok is False
    assert "failed" in msg.lower()


def test_dismiss_drops_without_running(manager):
    wf = _workflow(requires_confirmation=True)
    manager.pending_confirmations[wf.id] = wf
    manager.executor = MagicMock()
    ok, msg = manager.dismiss_workflow(wf.id)
    assert ok is True
    assert "skipping" in msg.lower()
    manager.executor.execute_workflow.assert_not_called()
    assert wf.id not in manager.pending_confirmations


def test_list_pending_shapes(manager):
    wf = _workflow()
    manager.pending_confirmations[wf.id] = wf
    pending = manager.list_pending()
    assert pending == [{"id": "wf-test", "name": "Test Workflow", "description": "Does nothing real"}]
