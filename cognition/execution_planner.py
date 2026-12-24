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
    _extract_param,
    dispatch_semantic_intent,
    extract_metrics_from_text,
    get_spec,
)

log = logging.getLogger("jarvis.execution_planner")

_CONNECTOR_RE = re.compile(
    r"\b(?:and\s+then|and\s+also|after\s+that|then|meanwhile|also|plus)\b|"
    r",\s*then\b|\band\b|;",
    re.I,
)
_OPS_PATTERN = (
    r"\b(tasks?|emails?|calendar|weather|temperature|cpu|ram|disk|"
    r"battery|contacts?|drive|schedule|reminder|files?|music|song)\b"
)
_BINDING_RE = re.compile(r"^\$([a-zA-Z0-9_\-]+)\.(message|status|data\.([a-zA-Z0-9_\-]+))$")


@dataclass(frozen=True)
class ExecutionStep:
    """Single validated step inside a multi-step ``ExecutionPlan``."""

    id: str
    intent: str
    entities: Dict[str, Any] = field(default_factory=dict)
    depends_on: Tuple[str, ...] = ()
    input_bindings: Dict[str, str] = field(default_factory=dict)
    # Independent steps (no depends_on, no bindings) never stop the plan: a
    # failing weather fetch must not cancel an unrelated scheduler listing.
    # Dependent steps keep the default and halt when their prerequisite fails.
    stop_on_failure: bool = False  # informational; orchestrator uses is_dependent()
    requires_confirmation: bool = False
    confidence: int = 90

    def is_dependent(self) -> bool:
        """True when this step needs an earlier step's output, so it halts
        when its prerequisite fails; independent steps never halt the plan."""
        return bool(self.depends_on) or bool(self.input_bindings)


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


# General clause separators for arbitrary N-command requests: commas,
# semicolons, sentence-ending "?", and every common command connector.
_CLAUSE_SPLIT_RE = re.compile(
    r"\s*(?:;|,(?!\d)|\?(?=\s|$)|\b(?:and\s+then|and\s+also|after\s+that|"
    r"then|meanwhile|also|plus|and)\b)\s*",
    re.I,
)
_IMPERATIVE_START_RE = re.compile(
    r"^(?:open|launch|start|close|quit|exit|kill|play|pause|resume|stop|skip|"
    r"next|previous|prev|increase|decrease|raise|lower|reduce|drop|bump|crank|"
    r"set|turn|mute|unmute|check|show|list|find|search|look\s+up|read|send|"
    r"add|create|schedule|write|take|lock|shutdown|shut\s+down|sleep|focus|"
    r"type|press|scroll|translate|get)\b",
    re.I,
)
_BARE_OP_ONLY_RE = re.compile(
    r"^(?:my\s+|the\s+)?(?:tasks?|emails?|calendar|weather|temperature|cpu|ram|"
    r"disk|battery|contacts?|drive|schedule|reminders?|files?|music|songs?)"
    r"(?:\s+(?:usage|status|list|level))?$",
    re.I,
)
_INFO_OPENER_RE = re.compile(
    r"^(?:what|who|why|how|when|where|which|whose|define|explain|describe|"
    r"tell\s+me|can\s+you\s+(?:tell|explain)|is|are|does|do|did)\b",
    re.I,
)
_PRONOUN_COMMAND_RE = re.compile(
    r"^(?:open|close|launch|start|show|check|play|find|send|read)\s+"
    r"(?:it|that|this|them|those|these)\b",
    re.I,
)
# A clause that refers back to an earlier clause ("add a task for it") needs
# step-output binding, which only the LLM planner can infer.
_ANAPHORA_RE = re.compile(r"\b(?:it|its|that|this|them|those|these)\b", re.I)
_METRIC_QUESTION_CUE_RE = re.compile(
    r"\b(?:percent(?:age)?|level|usage|status|left|remaining|load|used|using|"
    r"current(?:ly)?|how\s+much|how\s+many|my)\b",
    re.I,
)
_METRIC_ONLY_OPS = {"cpu", "ram", "disk", "battery"}


def _distinct_ops(text: str) -> set:
    """Normalised operation nouns named in one clause."""
    ops = set()
    for match in re.findall(_OPS_PATTERN, text, re.I):
        word = match.lower()
        if word.endswith("s") and word[:-1] in {"task", "email", "contact", "file", "song", "reminder"}:
            word = word[:-1]
        ops.add(word)
    return ops


def _clause_has_multiple_non_metric_ops(clause: str) -> bool:
    """True when one clause bundles several different capabilities.

    "check calendar, emails, tasks and weather" must reach the LLM planner:
    the deterministic classifier would claim only one of them and drop the
    rest. Multiple local metrics ("cpu, ram, disk") are one capability.
    """
    ops = _distinct_ops(clause)
    return len(ops) > 1 and bool(ops - _METRIC_ONLY_OPS)


def _looks_like_app_name(atom: str) -> bool:
    """True when a bare atom in an open-list is plausibly an app name.

    Supports "open brave,calculator,maps" and "open file explorer, notepad".
    Rejects data nouns ("tasks", "weather") that belong to other capabilities
    and full sentences that must stay their own clause.
    """
    words = atom.split()
    if not words or len(words) > 4:
        return False
    if _BARE_OP_ONLY_RE.match(atom):
        return False
    if "?" in atom:
        return False
    return True


def _build_clauses(text: str) -> List[str]:
    """Split an arbitrary N-operation request into independent clauses.

    Understands every common way a user joins commands — commas, semicolons,
    question marks, and connectors (and / and then / and also / then / after
    that / meanwhile / also / plus). Handles bare app lists after ``open``
    ("open brave,calculator,maps") and merges non-command fragments back into
    the previous clause so multi-word arguments ("play rock and roll",
    "tell me about black holes, relativity, and thermodynamics") stay intact.
    """
    from cognition.command_intent import classify_command, is_executable

    atoms = [
        a.strip(" ,?.!")
        for a in _CLAUSE_SPLIT_RE.split((text or "").strip())
    ]
    atoms = [a for a in atoms if a]
    clauses: List[str] = []
    prev_intent = ""
    for atom in atoms:
        classified = classify_command(atom)
        intent = ""
        if classified and is_executable(classified):
            intent = str(classified.get("intent") or "").strip()
        standalone = (
            bool(intent)
            or bool(_INFO_OPENER_RE.match(atom))
            or bool(_PRONOUN_COMMAND_RE.match(atom))
            or bool(_IMPERATIVE_START_RE.match(atom))
        )
        if clauses and not standalone:
            if prev_intent == "open_app" and _looks_like_app_name(atom):
                clauses.append("open " + atom)
                prev_intent = "open_app"
                continue
            clauses[-1] = f"{clauses[-1]} and {atom}"
            merged = classify_command(clauses[-1])
            prev_intent = (
                str(merged.get("intent") or "").strip()
                if merged and is_executable(merged)
                else ""
            )
            continue
        clauses.append(atom)
        prev_intent = intent
    return clauses


def _plan_mixed_request(text: str) -> Optional[ExecutionPlan]:
    """Deterministically plan requests composed of independent clauses.

    Examples:
        "what is AI and open brave" → [
            answer_question(query="what is AI"),
            open_app(app="brave"),
        ]
        "open brave and tell me battery percentage" → [
            open_app(app="brave"),
            get_system_info(info_type="battery"),
        ]
        "open brave,calculator,maps then tell me what is AI and meanwhile
         play a song and increase the volume" → six ordered steps.

    Fires only when every clause is independently classifiable and at least
    one clause is an executable command. Pure chat/questions and requests
    with cross-clause dependencies stay on the LLM planner.
    """
    s = (text or "").strip()
    if not s:
        return None
    clauses = _build_clauses(s)
    if len(clauses) < 2:
        return None

    from cognition.command_intent import classify_command, is_executable

    steps: List[ExecutionStep] = []
    has_command = False
    for idx, clause in enumerate(clauses, start=1):
        if _PRONOUN_COMMAND_RE.match(clause) or _ANAPHORA_RE.search(clause):
            return None
        if _clause_has_multiple_non_metric_ops(clause):
            return None
        classified = classify_command(clause)
        if classified and is_executable(classified):
            intent = str(classified.get("intent") or "").strip()
            spec = get_spec(intent)
            if spec is None:
                return None
            entities = classified.get("entities") or {}
            if not isinstance(entities, dict):
                return None
            if any(not _extract_param(entities, p) for p in spec.required_params):
                return None
            steps.append(
                ExecutionStep(
                    id=f"s{idx}",
                    intent=intent,
                    entities=dict(entities),
                    confidence=int(classified.get("confidence", 85) or 85),
                )
            )
            has_command = True
            continue
        if _INFO_OPENER_RE.match(clause):
            # Local metric questions ("tell me battery percentage", "what is
            # my CPU usage") are real system_info commands, not chat.
            metrics = extract_metrics_from_text(clause)
            if metrics and _METRIC_QUESTION_CUE_RE.search(clause):
                steps.append(
                    ExecutionStep(
                        id=f"s{idx}",
                        intent="get_system_info",
                        entities={"info_type": ", ".join(metrics)},
                        confidence=82,
                    )
                )
                has_command = True
                continue
            # System/Google operation nouns belong to their real capabilities
            # (handled by the LLM planner below), not to a chat answer.
            if re.search(_OPS_PATTERN, clause, re.I):
                return None
            steps.append(
                ExecutionStep(
                    id=f"s{idx}",
                    intent="answer_question",
                    entities={"query": clause},
                    confidence=85,
                )
            )
            continue
        return None

    if len(steps) < 2 or not has_command:
        return None
    return ExecutionPlan(raw_request=text, steps=steps)


def is_multi_step_candidate(text: str) -> bool:
    """Check if text describes multiple independent operations.

    Triggers on any sentence with a clear connector (plus at least one
    recognisable operation), OR on sentences that name two or more distinct
    operations even without a connecting word.

    Plain conversational sentences that merely join topics with "and"
    ("explain quantum mechanics, relativity, and thermodynamics") do not
    count as multi-step execution: they describe one informational question.
    """
    s = (text or "").strip()
    if not s:
        return False
    # Short requests only qualify when explicitly list-separated
    # ("open brave,calculator,maps"); plain two-word phrases stay single-step.
    if len(s.split()) < 3 and not re.search(r"[,;?]", s):
        return False
    # Count recognisable operation nouns; the >= 2 branch fires regardless of
    # connector, since two operations in one sentence are explicitly multi-step.
    ops = re.findall(_OPS_PATTERN, s, re.I)
    if len(ops) >= 2:
        return True
    # Connector present but fewer than two ops: only treat as multi-step when
    # at least one genuine operation noun is actually named. This keeps
    # chat-only sentences ("...and tell me a joke") out of the planner.
    if ops and _CONNECTOR_RE.search(s):
        return True
    return _plan_mixed_request(s) is not None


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
        needs_info: Optional[ExecutionResult] = None

        for step in plan.steps:
            # 1. Check prerequisites. A missing prerequisite of an INDEPENDENT
            #    step (no depends_on declared) never halts the plan.
            failed_deps = [d for d in step.depends_on if d not in completed or not completed[d].ok]
            if failed_deps:
                any_failed = True
                if step.is_dependent():
                    # A prerequisite failed: halt the plan without recording a
                    # phantom entry for a step that never ran. The failed
                    # prerequisite's own result is already in step_results.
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
                    label=_label_for(step.intent),
                )
                results.append((step.id, res))
                any_failed = True
                if step.is_dependent():
                    break
                continue

            # 3. Confirmation gate (never bypass privileged/destructive
            #    confirmation). Earlier successful steps are preserved in the
            #    report; the pending step is what needs the user's approval.
            needs_confirm = step.requires_confirmation or spec.requires_confirmation
            if needs_confirm and step.id not in approved:
                res = ExecutionResult(
                    ok=False,
                    status="pending",
                    message=f"Confirmation required before running '{step.intent}', Boss.",
                    capability=spec.capability,
                    intent=step.intent,
                    data={"step_id": step.id},
                    label=_label_for(step.intent),
                )
                results.append((step.id, res))
                any_failed = True
                break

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
                    label=_label_for(step.intent),
                )
                results.append((step.id, res))
                any_failed = True
                needs_info = res
                # Keep executing independent steps: one missing parameter must
                # not cancel unrelated operations.
                if step.is_dependent():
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
                    label=_label_for(step.intent),
                )
            if not out.label:
                out.label = _label_for(step.intent)

            results.append((step.id, out))
            completed[step.id] = out

            if out.ok:
                any_succeeded = True
            else:
                any_failed = True
                if out.status == "needs_info" and needs_info is None:
                    needs_info = out
                # Independent steps keep running; only a declared
                # stop_on_failure step halts the remaining plan.
                if step.is_dependent():
                    break

        summary = _format_report(results)
        if needs_info is not None and not any_succeeded:
            return PlanResult(ok=False, status="needs_info",
                              message=summary, step_results=results)
        if any_succeeded and not any_failed:
            return PlanResult(ok=True, status="success", message=summary, step_results=results)
        if any_succeeded and any_failed:
            return PlanResult(ok=False, status="partial", message=summary, step_results=results)
        if any(r.status == "pending" for _, r in results):
            return PlanResult(ok=False, status="pending", message=summary, step_results=results)
        return PlanResult(ok=False, status="failed", message=summary, step_results=results)


def _label_for(intent: str) -> str:
    return (intent or "operation").replace("_", " ").capitalize()


def _format_report(results: List[Tuple[str, ExecutionResult]]) -> str:
    """One line per requested operation: every step is represented, failed
    steps included. Nothing is silently dropped from the final response."""
    lines: List[str] = []
    for sid, r in results:
        label = r.label or sid
        msg = (r.message or "").strip()
        if not msg:
            msg = r.status
        lines.append(f"{label}: {msg}")
    return "\n".join(lines)


def _is_browser_search_workflow(text: str) -> bool:
    """True for the single-step 'open <search engine> and search for X' form."""
    if not re.match(
        r"^(?:open|launch|go\s+to)\s+(?:google|bing|duckduckgo)\b",
        text.strip(),
        re.I,
    ):
        return False
    if not re.search(r"\b(?:search|look\s+up)\b", text, re.I):
        return False
    clauses = [c.strip() for c in _build_clauses(text) if c.strip()]
    return len(clauses) == 2


def plan_multi_step(
    text: str,
    *,
    llm_fn: Optional[Callable[..., Optional[Dict[str, Any]]]] = None,
    timeout: float = 15.0,
    history: Optional[List[Dict[str, str]]] = None,
    assistant_only: Optional[List[str]] = None,
    memory_summary: str = "",
    task: str = "",
) -> Optional[ExecutionPlan]:
    """Use the existing AI provider to turn a multi-step NL request into an ``ExecutionPlan``.

    Returns ``None`` when the input is single-step (<2 steps), invalid JSON, or
    when the provider is unavailable so normal single-step routing continues.

    ``history`` (ordered ``{"user": ..., "jarvis": ...}`` turns) lets the
    planner reuse values already established in conversation — a location the
    user just gave, for instance — instead of re-asking or dropping a step.

    ``assistant_only`` (JARVIS-initiated lines with no user turn) and
    ``memory_summary`` are the two other context axes jarvis.py already builds
    via ``_build_ai_context()``; passing all three keeps the planner as
    context-aware as the chat layer instead of silently dropping memory and
    proactive lines.

    ``task`` is the canonical label of the pending follow-up question JARVIS
    asked the user — "what task should I add?" — so anaphoric references
    ("the task", "it", "that") in the reply resolve against that question
    rather than being treated as a fresh command.
    """
    # "open Google and search for X" is one browser-search workflow, handled
    # by classify_command/open_url. Splitting it would open Google twice and
    # search a malformed query, so leave it to the single-intent path.
    if _is_browser_search_workflow(text):
        return None
    mixed_plan = _plan_mixed_request(text)
    if mixed_plan is not None:
        return mixed_plan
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
        "Rules:\n"
        "- Independent operations get \"depends_on\": [] and no input_bindings; "
        "a failing independent step must not cancel the others.\n"
        "- Only use \"depends_on\"/\"input_bindings\" when a step genuinely needs "
        "an earlier step's output.\n"
        "- Reuse values already given in the conversation (location, names, queries); "
        "never invent parameter values, and leave a parameter out rather than guessing.\n"
        "- If the request is only a single action or pure chat, return {\"steps\": []}."
    )
    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if memory_summary:
        messages.append({"role": "system", "content": f"User context: {memory_summary}."})
    if task:
        messages.append({"role": "system", "content": f"Pending follow-up task from your last question: {task}."})
    for turn in (history or [])[-3:]:
        u = (turn.get("user") or "").strip()
        j = (turn.get("jarvis") or "").strip()
        if u:
            messages.append({"role": "user", "content": u})
        if j:
            messages.append({"role": "assistant", "content": j})
    for line in (assistant_only or [])[-3:]:
        if line:
            messages.append({"role": "assistant", "content": line})
    messages.append({"role": "user", "content": text})

    call_llm = llm_fn
    if call_llm is None:
        from core.ai_providers import chat_completion

        call_llm = chat_completion

    try:
        res_json = call_llm(
            messages=messages,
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
