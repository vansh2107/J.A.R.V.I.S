"""Safe Multi-Step Execution Planner & Orchestrator.

Extends ``cognition/capability_registry.py`` without creating a second
capability registry or modifying ``jarvis.py`` into a larger central handler.

Key guarantees:
- Single-step requests stay on the existing fast path (``is_multi_step_candidate``).
- Every step references an existing capability in ``capability_registry``.
- Earlier step outputs bind into later steps via explicit ``$step_id.field`` refs.
- Dependent steps are halted when a prerequisite fails (no silent skipping).
- Steps requiring confirmation halt with ``status="pending"`` unless explicitly
  approved (never bypassing ``SecureExecutionSandbox``).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from cognition.capability_registry import (
    CAPABILITY_CATALOG,
    ExecutionResult,
    dispatch_semantic_intent,
    get_spec,
)

log = logging.getLogger("jarvis.execution_planner")

_CONNECTOR_RE = re.compile(r"\b(?:and\s+then|then|after\s+that)\b|,\s*then\b|\band\b", re.I)
_BINDING_RE = re.compile(r"^\$([a-zA-Z0-9_\-]+)\.(message|status|data\.([a-zA-Z0-9_\-]+))$")


@dataclass(frozen=True)
class ExecutionStep:
    """Single validated step inside a multi-step ``ExecutionPlan``."""

    id: str
    intent: str
    entities: Dict[str, Any] = field(default_factory=dict)
    depends_on: Tuple[str, ...] = ()
    input_bindings: Dict[str, str] = field(default_factory=dict)
    stop_on_failure: bool = True
    requires_confirmation: bool = False
    confidence: int = 90


@dataclass
class ExecutionPlan:
    """Ordered list of execution steps for one natural-language request."""

    raw_request: str
    steps: List[ExecutionStep] = field(default_factory=list)


@dataclass
class PlanResult:
    """Structured outcome of executing an ``ExecutionPlan``."""

    ok: bool
    status: str  # "success" | "partial" | "failed" | "needs_info" | "pending" | "unsupported"
    message: str
    step_results: List[Tuple[str, ExecutionResult]] = field(default_factory=list)


def is_multi_step_candidate(text: str) -> bool:
    """Fast heuristic check so single-step commands never pay planner overhead."""
    s = (text or "").strip()
    if len(s.split()) < 4:
        return False
    return bool(_CONNECTOR_RE.search(s))


def resolve_bindings(
    entities: Dict[str, Any],
    input_bindings: Dict[str, str],
    completed: Dict[str, ExecutionResult],
) -> Tuple[Dict[str, Any], List[str]]:
    """Resolve ``$step_id.field`` bindings using actual completed step outputs.

    Returns ``(resolved_entities, unresolved_keys)``. Never fabricates values.
    """
    resolved = dict(entities or {})
    unresolved: List[str] = []

    for target_key, expr in (input_bindings or {}).items():
        m = _BINDING_RE.match(str(expr).strip())
        if not m:
            unresolved.append(target_key)
            continue
        ref_id, field_name, data_key = m.group(1), m.group(2), m.group(3)
        prev = completed.get(ref_id)
        if prev is None or not prev.ok:
            unresolved.append(target_key)
            continue
        if field_name == "message":
            val = prev.message
        elif field_name == "status":
            val = prev.status
        else:
            val = prev.data.get(data_key) if isinstance(prev.data, dict) else None
        if val is None or val == "":
            unresolved.append(target_key)
            continue
        resolved[target_key] = val

    return resolved, unresolved


class ExecutionOrchestrator:
    """Executes an ``ExecutionPlan`` sequentially with strict failure gating."""

    @staticmethod
    def execute_plan(
        plan: ExecutionPlan,
        *,
        dispatcher: Optional[Callable[..., Optional[ExecutionResult]]] = None,
        dispatch_kwargs: Optional[Dict[str, Any]] = None,
        approved_step_ids: Optional[set] = None,
    ) -> PlanResult:
        """Execute steps in order, stopping dependents if prerequisites fail."""
        if not plan.steps:
            return PlanResult(ok=False, status="unsupported", message="No executable steps in plan.")

        dispatch_fn = dispatcher or dispatch_semantic_intent
        extra_kw = dict(dispatch_kwargs or {})
        approved = set(approved_step_ids or ())

        completed: Dict[str, ExecutionResult] = {}
        results: List[Tuple[str, ExecutionResult]] = []
        any_succeeded = False
        any_failed = False

        for step in plan.steps:
            # 1. Check prerequisites
            failed_deps = [d for d in step.depends_on if d not in completed or not completed[d].ok]
            if failed_deps:
                res = ExecutionResult(
                    ok=False,
                    status="failed",
                    message=f"Skipped '{step.intent}': prerequisite(s) {', '.join(failed_deps)} did not succeed.",
                    intent=step.intent,
                    data={"skipped_due_to": failed_deps},
                )
                results.append((step.id, res))
                any_failed = True
                if step.stop_on_failure:
                    break
                continue

            # 2. Verify capability exists in the single shared registry
            spec = get_spec(step.intent)
            if spec is None:
                res = ExecutionResult(
                    ok=False,
                    status="unsupported",
                    message=f"Capability '{step.intent}' is not registered for multi-step execution.",
                    intent=step.intent,
                )
                results.append((step.id, res))
                any_failed = True
                if step.stop_on_failure:
                    break
                continue

            # 3. Confirmation gate (never bypass privileged/destructive confirmation)
            needs_confirm = step.requires_confirmation or spec.requires_confirmation
            if needs_confirm and step.id not in approved:
                res = ExecutionResult(
                    ok=False,
                    status="pending",
                    message=f"Confirmation required before running '{step.intent}', Boss.",
                    capability=spec.capability,
                    intent=step.intent,
                    data={"step_id": step.id},
                )
                results.append((step.id, res))
                return PlanResult(
                    ok=False,
                    status="pending",
                    message=res.message,
                    step_results=results,
                )

            # 4. Resolve data bindings from earlier outputs
            resolved_entities, unresolved = resolve_bindings(
                step.entities, step.input_bindings, completed
            )
            if unresolved:
                res = ExecutionResult(
                    ok=False,
                    status="needs_info",
                    message=f"Missing input(s) {', '.join(unresolved)} for '{step.intent}'.",
                    capability=spec.capability,
                    intent=step.intent,
                    data={"missing": unresolved},
                )
                results.append((step.id, res))
                any_failed = True
                if step.stop_on_failure:
                    break
                continue

            # 5. Dispatch through existing capability registry
            payload = {
                "type": "command",
                "intent": step.intent,
                "entities": resolved_entities,
                "confidence": step.confidence,
            }
            out = dispatch_fn(payload, **extra_kw)
            if out is None:
                out = ExecutionResult(
                    ok=False,
                    status="unhandled",
                    message=f"Step '{step.intent}' was not handled.",
                    capability=spec.capability,
                    intent=step.intent,
                )

            results.append((step.id, out))
            completed[step.id] = out

            if out.ok:
                any_succeeded = True
            else:
                any_failed = True
                if out.status == "needs_info":
                    return PlanResult(
                        ok=False,
                        status="needs_info",
                        message=out.message,
                        step_results=results,
                    )
                if step.stop_on_failure:
                    break

        summary = "\n".join(f"- {sid}: {r.message}" for sid, r in results)
        if any_succeeded and not any_failed:
            return PlanResult(ok=True, status="success", message=summary, step_results=results)
        if any_succeeded and any_failed:
            return PlanResult(ok=False, status="partial", message=summary, step_results=results)
        return PlanResult(ok=False, status="failed", message=summary, step_results=results)


def plan_multi_step(
    text: str,
    *,
    llm_fn: Optional[Callable[..., Optional[Dict[str, Any]]]] = None,
    timeout: float = 15.0,
) -> Optional[ExecutionPlan]:
    """Use the existing AI provider to turn a multi-step NL request into an ``ExecutionPlan``.

    Returns ``None`` when the input is single-step (<2 steps), invalid JSON, or
    when the provider is unavailable so normal single-step routing continues.
    """
    if not is_multi_step_candidate(text):
        return None

    catalog_desc = "\n".join(
        f"- {s.intent} (required: {list(s.required_params)}, optional: {list(s.optional_params)}): {s.description}"
        for s in CAPABILITY_CATALOG
    )
    system_prompt = (
        "You are a conservative multi-step planner for JARVIS.\n"
        "Return ONLY valid JSON: {\"steps\": [{\"id\": \"s1\", \"intent\": \"...\", "
        "\"entities\": {}, \"depends_on\": [], \"input_bindings\": {}}]}\n"
        "Use ONLY these intents:\n" + catalog_desc + "\n"
        "If the request is only a single action or pure chat, return {\"steps\": []}."
    )
    call_llm = llm_fn
    if call_llm is None:
        from core.ai_providers import chat_completion

        call_llm = chat_completion

    try:
        res_json = call_llm(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            temperature=0,
            timeout=timeout,
        )
        if not res_json:
            return None
        content = str(res_json["choices"][0]["message"]["content"]).strip()
        start = content.find("{")
        end = content.rfind("}") + 1
        if start == -1 or end <= start:
            return None
        parsed = json.loads(content[start:end])
    except Exception as exc:
        log.debug("plan_multi_step failed: %s", exc)
        return None

    raw_steps = parsed.get("steps") if isinstance(parsed, dict) else None
    if not isinstance(raw_steps, list) or len(raw_steps) < 2:
        return None

    steps: List[ExecutionStep] = []
    for idx, item in enumerate(raw_steps, start=1):
        if not isinstance(item, dict) or not item.get("intent"):
            continue
        steps.append(
            ExecutionStep(
                id=str(item.get("id") or f"s{idx}"),
                intent=str(item["intent"]).strip(),
                entities=item.get("entities") if isinstance(item.get("entities"), dict) else {},
                depends_on=tuple(str(d) for d in (item.get("depends_on") or [])),
                input_bindings=item.get("input_bindings") if isinstance(item.get("input_bindings"), dict) else {},
                requires_confirmation=bool(item.get("requires_confirmation", False)),
            )
        )
    if len(steps) < 2:
        return None
    return ExecutionPlan(raw_request=text, steps=steps)
