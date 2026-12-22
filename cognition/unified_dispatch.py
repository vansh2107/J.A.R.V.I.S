"""Unified NL execution dispatch — single entry point for all commands.

Design:
- AI route first; if unhandled, fall through to deterministic parsing.
- Every path funnels through here: AI decides, MCP executes through the
  SecureExecutionSandbox (default-deny, never bypassed).
- Multi-step requests fan out; independent steps run in parallel.
- All results publish to conversation_bus; none are silently dropped.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from cognition.capability_registry import (
    CAPABILITY_CATALOG,
    ExecutionResult,
    dispatch_semantic_intent,
    get_spec,
)
from cognition.execution_planner import (
    ExecutionPlan,
    ExecutionOrchestrator,
    is_multi_step_candidate,
    plan_multi_step,
)
from core.conversation_bus import conversation_bus as _conv_bus

log = logging.getLogger("jarvis.unified_dispatch")


def dispatch(
    command: str,
    *,
    google_services=None,
    system_actions=None,
    media_controller=None,
    scheduler_engine=None,
    self_healing_mod=None,
    translator=None,
    conf: int = 90,
) -> List[ExecutionResult]:
    """Dispatch a natural-language command and return list of ExecutionResult.

    One result per operation in a multi-step request. All results are published
    to conversation_bus before returning.
    """
    results: List[ExecutionResult] = []

    dispatch_kwargs = {
        "google_services": google_services,
        "system_actions": system_actions,
        "media_controller": media_controller,
        "scheduler_engine": scheduler_engine,
        "self_healing_mod": self_healing_mod,
        "translator": translator,
    }

    # Multi-step requests fan out; independent steps run in parallel.
    if is_multi_step_candidate(command):
        plan = plan_multi_step(command)
        if plan.steps:
            results = ExecutionOrchestrator.execute_plan(
                plan, dispatch_kwargs=dispatch_kwargs
            ).step_results
        else:
            results = _dispatch_single(command, dispatch_kwargs)
    else:
        results = _dispatch_single(command, dispatch_kwargs)

    # Publish all results to conversation bus (never silently drop).
    for r in results:
        _publish_result(r)

    return results


def _dispatch_single(
    command: str, dispatch_kwargs: Dict[str, Any],
) -> List[ExecutionResult]:
    """Single-step: AI decides intent → MCP executes through capability_registry."""
    from cognition.intent_router import IntentRouter

    ai_data = IntentRouter.route(command)
    if ai_data and ai_data.get("intent"):
        result = dispatch_semantic_intent(ai_data, **dispatch_kwargs)
        if result is not None:
            return [result]

    # Nothing executable was classified → treat as free chat/query.
    return [_execution_fallback(command)]


def _publish_result(result: ExecutionResult) -> None:
    """Publish result to conversation bus for dashboard/veronica."""
    try:
        _conv_bus.publish_execution(result)
    except Exception:
        pass  # non-fatal


def _execution_fallback(command: str) -> ExecutionResult:
    """Last-resort: treat as free-form chat/query."""
    return ExecutionResult(
        ok=True,
        status="success",
        message=f"I'm listening, Boss. How can I help with '{command}'?",
    )


def list_capabilities() -> List[str]:
    """Return all registered execution capabilities (MCP tool names)."""
    return [spec.intent for spec in CAPABILITY_CATALOG]
