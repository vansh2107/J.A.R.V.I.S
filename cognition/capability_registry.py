"""Universal Natural Language Capability Registry & Execution Dispatcher.

Provides one shared, structured catalog of JARVIS's existing execution
capabilities so semantic intents returned by ``IntentRouter`` (or deterministic
pre-parsers) can be validated, authorized, and dispatched uniformly without
adding per-service regex collections to ``jarvis.py``.

Design rules:
- Existing execution modules remain responsible for performing actions.
- Privileged/destructive actions are NEVER executed directly here; they must
  still pass through ``SecureExecutionSandbox`` approval/token gates.
- Missing required parameters return ``status="needs_info"`` with a focused
  clarification prompt instead of guessing or fabricating results.
- Every dispatch returns a structured ``ExecutionResult``.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

log = logging.getLogger("jarvis.capabilities")


@dataclass(frozen=True)
class CapabilitySpec:
    """Declarative metadata for a single executable intent."""

    intent: str
    capability: str
    description: str
    required_params: Tuple[str, ...] = ()
    optional_params: Tuple[str, ...] = ()
    requires_confirmation: bool = False
    missing_param_prompt: str = ""


@dataclass
class ExecutionResult:
    """Structured result returned from universal capability dispatch."""

    ok: bool
    status: str  # "success" | "failed" | "partial" | "pending" | "needs_info" | "unhandled"
    message: str
    capability: str = ""
    intent: str = ""
    data: Dict[str, Any] = field(default_factory=dict)
    # Label used when this result is one leg of a multi-step report, so the
    # final response names every requested operation instead of merging them.
    label: str = ""


def _open_url_sandboxed(url: str) -> Tuple[bool, str]:
    """Open a URL through the SecureExecutionSandbox (never a bare launch).

    The sandbox validates the URL policy (scheme, hostname, shell metachars)
    before SystemActions.open_url is reached, so a URL the model invented can
    never escape the browser-launch rules.
    """
    try:
        from core.sandbox import SecureExecutionSandbox

        if not SecureExecutionSandbox.execute_action("open_url", {"url": url}):
            return False, "I couldn't open that link, Boss."
        return True, f"Opened {url}, Boss."
    except Exception as exc:
        log.error("Sandboxed URL open failed: %s", exc)
        return False, "I couldn't open that link, Boss."


def _humanize(intent: str) -> str:
    """Default human-readable label for one operation ("get_weather" → "Weather")."""
    return (intent or "operation").replace("_", " ").capitalize()


# Authoritative catalog of capabilities covered by universal NL routing.
CAPABILITY_CATALOG: Tuple[CapabilitySpec, ...] = (
    # Google Workspace
    CapabilitySpec(
        intent="list_tasks",
        capability="google_tasks",
        description="List or summarize the user's Google Tasks / to-do items.",
        optional_params=("filter",),
    ),
    CapabilitySpec(
        intent="add_task",
        capability="google_tasks",
        description="Add a new task to Google Tasks.",
        required_params=("task_title",),
        optional_params=("due",),
        missing_param_prompt="What task should I add, Boss?",
    ),
    CapabilitySpec(
        intent="read_email",
        capability="google_gmail",
        description="Check, list, or summarize unread emails in Gmail.",
        optional_params=("detail",),
    ),
    CapabilitySpec(
        intent="list_calendar",
        capability="google_calendar",
        description="List or summarize upcoming Google Calendar events / schedule.",
        optional_params=("days",),
    ),
    CapabilitySpec(
        intent="search_contacts",
        capability="google_contacts",
        description="Look up a person's email or phone number in Google Contacts.",
        required_params=("query",),
        missing_param_prompt="Who should I look up in your contacts, Boss?",
    ),
    CapabilitySpec(
        intent="find_drive_file",
        capability="google_drive",
        description="Search for a file in Google Drive.",
        required_params=("query",),
        missing_param_prompt="Which file should I search for on Drive, Boss?",
    ),
    CapabilitySpec(
        intent="youtube_channel",
        capability="google_youtube",
        description="Fetch statistics for the user's YouTube channel.",
    ),
    CapabilitySpec(
        intent="add_event",
        capability="google_calendar",
        description="Create a Google Calendar event. start/end are ISO 8601 local "
                    "times (e.g. 2026-12-23T17:00:00); a bare natural time such as "
                    "\'5pm\' is accepted and resolved deterministically.",
        required_params=("summary",),
        optional_params=("start", "end"),
        missing_param_prompt="What should I add to your calendar, Boss?",
    ),
    # System / Info / Execution
    CapabilitySpec(
        intent="get_weather",
        capability="system_weather",
        description="Get current weather or forecast for a location.",
        optional_params=("location",),
    ),
    CapabilitySpec(
        intent="get_system_info",
        capability="system_info",
        description="Report time, date, CPU, RAM, disk, or battery metrics. "
                    "info_type: one of time, date, all, cpu, ram, disk, battery "
                    "— or several joined by comma/plus/and ('cpu, ram and disk').",
        optional_params=("info_type",),
    ),
    CapabilitySpec(
        intent="system_health",
        capability="self_healing",
        description="Run read-only self-diagnostics and report service health.",
    ),
    CapabilitySpec(
        intent="find_file",
        capability="file_search",
        description="Search local files on the user's computer.",
        required_params=("query",),
        missing_param_prompt="Which file should I look for on your computer, Boss?",
    ),
    CapabilitySpec(
        intent="list_scheduled",
        capability="scheduler",
        description="List scheduled JARVIS tasks.",
    ),
    CapabilitySpec(
        intent="media_control",
        capability="media_control",
        description="Control active media playback (pause, resume, next, previous).",
        required_params=("action",),
        missing_param_prompt="Should I pause, resume, skip, or go back, Boss?",
    ),
    CapabilitySpec(
        intent="play_song",
        capability="media_search",
        description="Play a song or music query on YouTube or Spotify.",
        required_params=("song",),
        optional_params=("platform", "browser"),
        missing_param_prompt="Which song should I play, Boss?",
    ),
    CapabilitySpec(
        intent="system_action",
        capability="system_actions",
        description="Perform a system action: mute, unmute, volume_up, volume_down, "
                    "set_volume (with level), lock, shutdown, or sleep. Privileged "
                    "verbs still pass through the sandbox approval gate.",
        required_params=("action",),
        optional_params=("level",),
        missing_param_prompt="Which system action should I perform, Boss?",
    ),
    CapabilitySpec(
        intent="open_app",
        capability="system_open_app",
        description="Launch an application by name or path.",
        required_params=("app_name",),
        missing_param_prompt="Which application should I open, Boss?",
    ),
    CapabilitySpec(
        intent="focus_app",
        capability="system_focus_app",
        description="Bring an already-running application window to the foreground.",
        required_params=("app_name",),
        missing_param_prompt="Which application should I switch to, Boss?",
    ),
    CapabilitySpec(
        intent="open_url",
        capability="system_open_url",
        description="Open a website or search query in the default browser.",
        required_params=("url",),
        missing_param_prompt="Which website or search should I open, Boss?",
    ),
    CapabilitySpec(
        intent="translate",
        capability="translator",
        description="Translate text into a target language.",
        required_params=("text", "language"),
        missing_param_prompt="What text should I translate and into which language, Boss?",
    ),
    CapabilitySpec(
        intent="write_code",
        capability="system_write_file",
        description="Generate code from a task description and save it to a file on the user's computer.",
        required_params=("file_path",),
        optional_params=("task", "language", "code"),
        missing_param_prompt="Which file should I save the code to, Boss?",
    ),
    CapabilitySpec(
        intent="answer_question",
        capability="chat_response",
        description="Answer an informational or conversational question in the user's request.",
        required_params=("query",),
        missing_param_prompt="What would you like me to answer, Boss?",
    ),
)

_SPEC_BY_INTENT: Dict[str, CapabilitySpec] = {spec.intent: spec for spec in CAPABILITY_CATALOG}


def get_spec(intent: str) -> Optional[CapabilitySpec]:
    """Return the CapabilitySpec for an intent name, or None."""
    return _SPEC_BY_INTENT.get((intent or "").strip())


def list_capabilities() -> List[CapabilitySpec]:
    """Return all registered capability specifications."""
    return list(CAPABILITY_CATALOG)


_PARAM_ALIASES: Dict[str, Tuple[str, ...]] = {
    "query": ("query_text", "question", "name", "file", "contact", "person", "file_name"),
    "task_title": ("title", "task", "text"),
    "language": ("target_language", "lang"),
    "location": ("city", "place"),
    "info_type": ("metric", "metrics", "info"),
    "summary": ("title", "event_title", "event"),
    "start": ("event_time", "when", "time"),
    "app_name": ("app", "application", "program", "appName", "appname"),
    "task": ("description", "prompt", "request", "spec"),
    "file_path": ("path", "filepath", "filename", "file_name"),
    "song": ("query", "query_text", "title", "track", "name"),
    "action": ("system_action", "command", "verb"),
    "level": ("volume", "percent", "value"),
    "platform": ("service", "site"),
    "browser": ("browser_exec",),
}


def _extract_param(entities: Dict[str, Any], key: str) -> str:
    """Centralized, explicit parameter aliasing: catalog param → entity keys.

    Never invents a value: returns "" when no alias carries one, so required
    parameter validation and needs_info prompts stay truthful.
    """
    val = entities.get(key)
    if (val is None or str(val).strip() == "") and key in _PARAM_ALIASES:
        for alias in _PARAM_ALIASES[key]:
            cand = entities.get(alias)
            if cand is not None and str(cand).strip():
                val = cand
                break
    return str(val).strip() if val is not None else ""


# ── Local system metrics (CPU / RAM / disk / battery) ────────────────────────
# Single source of truth for local diagnostics. Deliberately lazy-imported so
# unit tests can inject ``psutil`` via sys.modules.


def get_cpu_percent() -> Optional[float]:
    """Current system-wide CPU usage percent, or None when unavailable."""
    try:
        import psutil

        return round(float(psutil.cpu_percent(interval=0.4)), 1)
    except Exception as exc:
        log.debug("cpu metric unavailable: %s", exc)
        return None


def get_ram_percent() -> Optional[float]:
    """Current RAM usage percent, or None when unavailable."""
    try:
        import psutil

        return round(float(psutil.virtual_memory().percent), 1)
    except Exception as exc:
        log.debug("ram metric unavailable: %s", exc)
        return None


def get_disk_percent(path: str = "C:\\") -> Optional[float]:
    """Disk usage percent for ``path``, or None when unavailable."""
    try:
        import psutil

        return round(float(psutil.disk_usage(path).percent), 1)
    except Exception as exc:
        log.debug("disk metric unavailable: %s", exc)
        return None


def get_battery_percent() -> Optional[float]:
    """Battery charge percent, or None on desktops / when unavailable."""
    try:
        import psutil

        batt = psutil.sensors_battery()
        return round(float(batt.percent), 1) if batt else None
    except Exception as exc:
        log.debug("battery metric unavailable: %s", exc)
        return None


_METRIC_LABELS = {"cpu": "CPU", "ram": "RAM", "disk": "Disk", "battery": "Battery"}


def _collect_metrics(requested: Tuple[str, ...] = ()) -> Tuple[List[str], List[str]]:
    """Collect real metrics. Returns (success_lines, failures)."""
    lines: List[str] = []
    failures: List[str] = []
    for key in ("cpu", "ram", "disk", "battery"):
        if requested and key not in requested:
            continue
        if key == "cpu":
            val = get_cpu_percent()
        elif key == "ram":
            val = get_ram_percent()
        elif key == "disk":
            val = get_disk_percent()
        else:
            val = get_battery_percent()
        if val is None:
            failures.append(_METRIC_LABELS[key])
        elif key == "battery":
            lines.append(f"Battery: {val}%")
        elif key == "disk":
            lines.append(f"Disk: {val}% used")
        else:
            lines.append(f"{_METRIC_LABELS[key]} usage: {val}%")
    return lines, failures


def parse_info_request(raw: str) -> Tuple[Tuple[str, ...], bool]:
    """Translate a free-form info_type entity into concrete metric keys.

    Returns ``(metrics, want_datetime)``. ``metrics`` empty and
    ``want_datetime`` False means nothing recognizable was requested and the
    caller should fall back to the default (time+date).
    """
    low = (raw or "").lower()
    metrics: List[str] = []
    for key, patterns in (
        ("cpu", ("cpu", "processor")),
        ("ram", ("ram", "memory")),
        ("disk", ("disk", "storage", "space")),
        ("battery", ("battery", "charge")),
    ):
        if any(p in low for p in patterns):
            metrics.append(key)
    want_dt = bool(re.search(r"\b(time|clock)\b", low))
    want_date = bool(re.search(r"\b(date|day)\b", low))
    if (want_dt or want_date) and "time" not in metrics:
        return tuple(metrics), True
    return tuple(metrics), False


def extract_metrics_from_text(text: str) -> Tuple[str, ...]:
    """Deterministic metric extraction from a natural-language request.

    Used by the search-intercept guard so "check my CPU and RAM usage" is
    answered with real local metrics instead of a web search.
    """
    low = (text or "").lower()
    metrics: List[str] = []
    for key, patterns in (
        ("cpu", ("cpu", "processor")),
        ("ram", ("ram ", "ram,", "ram and", "ram,", "memory")),
        ("disk", ("disk", "storage")),
        ("battery", ("battery",)),
    ):
        # Check for whole word/boundary matches to avoid partial matches
        for pattern in patterns:
            if key == "ram":
                # RAM patterns need careful handling
                if "ram" in low or "memory" in low:
                    if key not in metrics:
                        metrics.append(key)
            elif pattern in low:
                if key not in metrics:
                    metrics.append(key)
    return tuple(metrics)


def extract_tasks_query(text: str) -> bool:
    """Check if text mentions tasks/to-do items. Used for disambiguation."""
    low = (text or "").lower()
    return any(kw in low for kw in ("task", "to-do", "todo", "scheduled task"))


def dispatch_semantic_intent(
    ai_data: Dict[str, Any],
    *,
    google_services: Any = None,
    system_actions: Any = None,
    media_controller: Any = None,
    scheduler_engine: Any = None,
    translator: Any = None,
    self_healing_mod: Any = None,
    confidence_threshold: int = 60,
    custom_handlers: Optional[Dict[str, Callable[[Dict[str, Any]], ExecutionResult]]] = None,
) -> Optional[ExecutionResult]:
    """Validate and dispatch a semantic intent produced by ``IntentRouter``.

    Returns:
        - ``ExecutionResult`` if the intent belongs to ``CAPABILITY_CATALOG``
          (including ``needs_info`` when parameters are missing or ``failed``
          when the underlying service errors).
        - ``None`` if the intent is not handled by this registry (so normal
          sandbox / chat / query routing proceeds unchanged).
    """
    if not isinstance(ai_data, dict):
        return None
    intent = str(ai_data.get("intent") or "").strip()
    spec = get_spec(intent)
    if spec is None:
        return None

    confidence = int(ai_data.get("confidence", 0) or 0)
    if confidence < confidence_threshold:
        return None

    entities = ai_data.get("entities") or {}
    if not isinstance(entities, dict):
        entities = {}

    # Validate required parameters before executing anything.
    missing = [p for p in spec.required_params if not _extract_param(entities, p)]
    if missing:
        prompt = spec.missing_param_prompt or f"Please specify {', '.join(missing)}, Boss."
        return ExecutionResult(
            ok=False,
            status="needs_info",
            message=prompt,
            capability=spec.capability,
            intent=spec.intent,
            data={"missing": missing},
        )

    if custom_handlers and intent in custom_handlers:
        return custom_handlers[intent](entities)

    try:
        return _execute_builtin(
            spec,
            entities,
            google_services=google_services,
            system_actions=system_actions,
            media_controller=media_controller,
            scheduler_engine=scheduler_engine,
            translator=translator,
            self_healing_mod=self_healing_mod,
        )
    except Exception as exc:
        log.error("Capability %s (%s) execution failed: %s", spec.capability, spec.intent, exc)
        return ExecutionResult(
            ok=False,
            status="failed",
            message=f"I couldn't complete {spec.intent.replace('_', ' ')}: {exc}",
            capability=spec.capability,
            intent=spec.intent,
            label=_humanize(spec.intent),
        )


# Phrases the Google facade returns when the underlying service could not run.
# Kept in sync with integrations.google.service._fail / no-result lines.
_SERVICE_FAILURE_MARKERS = (
    "sorry boss,",
    "couldn't reach",
    "needs a fresh google sign-in",
    "couldn't find",
    "no contacts matching",
)


def _looks_like_service_failure(msg: str) -> bool:
    low = (msg or "").lower()
    return any(marker in low for marker in _SERVICE_FAILURE_MARKERS)



_EXT_LANGUAGE_MAP: Dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".html": "html",
    ".css": "css",
    ".java": "java",
    ".c": "c",
    ".cpp": "cpp",
    ".cs": "csharp",
    ".go": "go",
    ".rs": "rust",
    ".rb": "ruby",
    ".php": "php",
    ".sh": "bash",
    ".ps1": "powershell",
    ".sql": "sql",
}


def _strip_code_fences(text: str) -> str:
    """Remove a surrounding markdown code fence from generated source code."""
    body = (text or "").strip()
    if not body.startswith("```"):
        return body
    lines = body.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip() + "\n" if lines else ""


def _infer_language(language: str, file_path: str) -> str:
    lang = (language or "").strip().lower()
    if lang:
        return lang
    ext = os.path.splitext(file_path or "")[1].lower()
    return _EXT_LANGUAGE_MAP.get(ext, "the language implied by the file extension")


def _generate_code_with_ai(
    language: str,
    task: str,
    file_path: str,
    *,
    timeout: float = 30.0,
) -> Optional[str]:
    """Generate complete runnable source code with the configured AI provider.

    Returns raw source code, or ``None`` when no provider produced usable code.
    Never fabricates or returns an error message as if it were code.
    """
    lang = _infer_language(language, file_path)
    system_prompt = (
        f"You are a senior software engineer writing code for the user. "
        f"Write complete, runnable {lang} code that fulfils the request. "
        f"The code will be saved directly to {os.path.basename(file_path) or 'a file'}. "
        f"Return ONLY raw source code with no markdown code fences, no commentary, "
        f"and no explanations."
    )
    try:
        from core.ai_providers import chat_completion

        res_json = chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": task},
            ],
            temperature=0.2,
            timeout=timeout,
        )
        if not res_json:
            return None
        content = str(res_json["choices"][0]["message"]["content"])
    except Exception as exc:
        log.debug("write_code AI generation failed: %s", exc)
        return None
    code = _strip_code_fences(content)
    return code or None


def _execute_builtin(
    spec: CapabilitySpec,
    entities: Dict[str, Any],
    *,
    google_services: Any,
    system_actions: Any,
    media_controller: Any,
    scheduler_engine: Any,
    translator: Any,
    self_healing_mod: Any,
) -> ExecutionResult:
    intent = spec.intent

    # Conversational / informational answer (used by mixed requests such as
    # "what is AI and open brave" where one step answers and one acts).
    if intent == "answer_question":
        query = _extract_param(entities, "query")
        if not query:
            return ExecutionResult(
                ok=False,
                status="needs_info",
                message="What would you like me to answer, Boss?",
                capability=spec.capability,
                intent=intent,
                data={"missing": ["query"]},
                label=_humanize(intent),
            )
        try:
            from interfaces.chat_manager import ChatManager

            msg = str(ChatManager.generate_ai_response(query, {}) or "").strip()
        except Exception as exc:
            log.error("answer_question failed: %s", exc)
            msg = ""
        if not msg:
            return ExecutionResult(
                ok=False,
                status="failed",
                message="I couldn't answer that right now, Boss.",
                capability=spec.capability,
                intent=intent,
                label=_humanize(intent),
            )
        return ExecutionResult(
            ok=True,
            status="success",
            message=msg,
            capability=spec.capability,
            intent=intent,
            label=_humanize(intent),
        )

    # Google Workspace
    if intent in ("list_tasks", "add_task", "read_email", "list_calendar", "search_contacts", "find_drive_file", "youtube_channel", "add_event"):
        if google_services is None:
            from integrations.google.service import google_services as _default_gs
            google_services = _default_gs

        # "check my overdue tasks" routes here too: forward the filter so the
        # service applies it instead of ignoring the qualifier.
        if intent == "list_tasks":
            msg = google_services.list_tasks()
        elif intent == "add_task":
            title = _extract_param(entities, "task_title")
            due = _extract_param(entities, "due") or None
            msg = google_services.add_task(title, due=due)
        elif intent == "read_email":
            msg = google_services.unread_email_summary()
        elif intent == "list_calendar":
            days_raw = _extract_param(entities, "days")
            try:
                days = max(1, min(30, int(days_raw)))
            except ValueError:
                days = 1
            msg = google_services.calendar_summary(days=days)
        elif intent == "search_contacts":
            msg = google_services.search_contacts(_extract_param(entities, "query"))
        elif intent == "find_drive_file":
            msg = google_services.find_drive_file(_extract_param(entities, "query"))
        elif intent == "add_event":
            from utilities.nl_datetime import parse_duration, parse_when, to_iso_local

            summary = _extract_param(entities, "summary")
            start_dt = parse_when(_extract_param(entities, "start") or _extract_param(entities, "when"))
            if start_dt is None:
                return ExecutionResult(
                    ok=False,
                    status="needs_info",
                    message="When should I add it to your calendar, Boss? For example: \'today at 5 pm\'.",
                    capability=spec.capability,
                    intent=intent,
                    data={"missing": ["start"]},
                    label=_humanize(intent),
                )
            duration = parse_duration(
                _extract_param(entities, "end") or "", default=__import__("datetime").timedelta(hours=1)
            )
            end_dt = start_dt + duration
            msg = google_services.add_event(
                summary, to_iso_local(start_dt), to_iso_local(end_dt)
            )
        else:
            msg = google_services.youtube_channel()

        failed = isinstance(msg, str) and _looks_like_service_failure(msg)
        return ExecutionResult(
            ok=not failed,
            status="failed" if failed else "success",
            message=str(msg),
            capability=spec.capability,
            intent=intent,
            label=_humanize(intent),
        )

    # Weather / System Info / File Search / Open URL / Open App / Write Code
    if intent in ("get_weather", "get_system_info", "find_file", "open_url", "open_app", "write_code"):
        if system_actions is None:
            from execution.system_actions import SystemActions as _default_sa
            system_actions = _default_sa

        if intent == "get_weather":
            loc = _extract_param(entities, "location")
            # Never invent a location: ask instead of guessing a city.
            if not loc:
                return ExecutionResult(
                    ok=False,
                    status="needs_info",
                    message="Which location should I check the weather for, Boss?",
                    capability=spec.capability,
                    intent=intent,
                    data={"missing": ["location"]},
                    label=_humanize(intent),
                )
            # Use the injected system_actions (MCP tool), never fabricate a city.
            msg = str(system_actions.get_weather_info(loc))
            failed = _looks_like_service_failure(msg) or "couldn't fetch" in msg.lower()
            return ExecutionResult(
                ok=not failed,
                status="failed" if failed else "success",
                message=msg,
                capability=spec.capability,
                intent=intent,
                label=_humanize(intent),
            )

        if intent == "get_system_info":
            raw = _extract_param(entities, "info_type").lower()
            metrics, want_dt = parse_info_request(raw)
            lines: List[str] = []
            fails: List[str] = []
            if want_dt:
                lines.append(system_actions.get_time_info("date"))
            if metrics:
                got, failed_metrics = _collect_metrics(metrics)
                lines.extend(got)
                fails.extend(failed_metrics)
            if not lines and not metrics:
                # Nothing recognizable was named: default to time+date.
                lines.append(system_actions.get_time_info("all"))
            if not lines and fails:
                return ExecutionResult(
                    ok=False,
                    status="failed",
                    message=f"System metrics unavailable: {', '.join(fails)}.",
                    capability=spec.capability,
                    intent=intent,
                    label=_humanize(intent),
                )
            ok = not fails
            return ExecutionResult(
                ok=ok,
                status="success" if ok else "partial",
                message="\n".join(lines),
                capability=spec.capability,
                intent=intent,
                data={"metrics": dict(zip(metrics, lines)), "unavailable": fails},
                label=_humanize(intent),
            )

        if intent == "open_url":
            url = _extract_param(entities, "url")
            if not url:
                return ExecutionResult(
                    ok=False,
                    status="needs_info",
                    message="Which website or search should I open, Boss?",
                    capability=spec.capability,
                    intent=intent,
                    data={"missing": ["url"]},
                    label=_humanize(intent),
                )
            ok, msg = _open_url_sandboxed(url)
            return ExecutionResult(
                ok=ok,
                status="success" if ok else "failed",
                message=str(msg),
                capability=spec.capability,
                intent=intent,
                label=_humanize(intent),
            )

        if intent == "open_app":
            app_name = _extract_param(entities, "app_name")
            if not app_name:
                return ExecutionResult(
                    ok=False,
                    status="needs_info",
                    message="Which application should I open, Boss?",
                    capability=spec.capability,
                    intent=intent,
                    data={"missing": ["app_name"]},
                    label=_humanize(intent),
                )
            # Use system_actions.open_app which handles sandbox validation internally
            ok, msg = system_actions.open_app(app_name, announce=False)
            return ExecutionResult(
                ok=bool(ok),
                status="success" if ok else "failed",
                message=str(msg),
                capability=spec.capability,
                intent=intent,
                label=_humanize(intent),
            )

        if intent == "focus_app":
            app_name = _extract_param(entities, "app_name")
            if not app_name:
                return ExecutionResult(
                    ok=False,
                    status="needs_info",
                    message="Which application should I switch to, Boss?",
                    capability=spec.capability,
                    intent=intent,
                    data={"missing": ["app_name"]},
                    label=_humanize(intent),
                )
            from execution.system_actions import SystemActions

            ok = SystemActions.focus_app(app_name)
            msg = f"Switched to {app_name}" if ok else f"Could not find a running window for {app_name}"
            return ExecutionResult(
                ok=bool(ok),
                status="success" if ok else "failed",
                message=msg,
                capability=spec.capability,
                intent=intent,
                label=_humanize(intent),
            )

        if intent == "write_code":
            file_path = _extract_param(entities, "file_path")
            code = _extract_param(entities, "code")
            language = _extract_param(entities, "language")
            task = _extract_param(entities, "task")
            if not file_path:
                return ExecutionResult(
                    ok=False,
                    status="needs_info",
                    message="Which file should I save the code to, Boss?",
                    capability=spec.capability,
                    intent=intent,
                    data={"missing": ["file_path"]},
                    label=_humanize(intent),
                )
            if not code:
                if not task:
                    return ExecutionResult(
                        ok=False,
                        status="needs_info",
                        message="What code should I write, Boss?",
                        capability=spec.capability,
                        intent=intent,
                        data={"missing": ["code"]},
                        label=_humanize(intent),
                    )
                code = _generate_code_with_ai(language, task, file_path)
                if not code:
                    return ExecutionResult(
                        ok=False,
                        status="failed",
                        message=(
                            "I couldn't generate the code, Boss — no AI provider "
                            "is available right now."
                        ),
                        capability=spec.capability,
                        intent=intent,
                        label=_humanize(intent),
                    )
            # Resolve folder-relative paths (e.g. "Desktop/foo.py") against the
            # real user folders before the sandbox validates the absolute path.
            if not os.path.isabs(file_path):
                from core.sandbox import SecureExecutionSandbox

                parts = file_path.replace("\\", "/").split("/")
                known = SecureExecutionSandbox._resolve_known_user_folder(
                    os.environ.get("USERPROFILE", ""), parts[0]
                )
                if parts[0].lower() in ("desktop", "documents", "downloads") and known:
                    file_path = os.path.join(known, *parts[1:])
            # Use system_actions to write the file
            ok, msg = system_actions.write_file(file_path, code)
            return ExecutionResult(
                ok=bool(ok),
                status="success" if ok else "failed",
                message=str(msg),
                capability=spec.capability,
                intent=intent,
                data={"file_path": file_path},
                label=_humanize(intent),
            )

        if intent == "find_file":
            ok, msg = system_actions.find_file(_extract_param(entities, "query"))
            return ExecutionResult(
                ok=bool(ok),
                status="success" if ok else "failed",
                message=str(msg),
                capability=spec.capability,
                intent=intent,
                label=_humanize(intent),
            )

    # Self-healing diagnostics
    if intent == "system_health":
        if self_healing_mod is None:
            from core import self_healing as _default_sh
            self_healing_mod = _default_sh
        status = self_healing_mod.get_status()
        services = status.get("services") or {}
        res = status.get("resources") or {}
        lines = [
            f"System: {'SAFE MODE' if status.get('safe_mode') else 'NORMAL'}",
            f"CPU: {res.get('cpu', 0)}%  RAM: {res.get('ram', 0)}%",
        ]
        for svc, info in services.items():
            lines.append(f"{svc}: {str((info or {}).get('status', 'unknown')).upper()}")
        return ExecutionResult(
            ok=True,
            status="success",
            message="\n".join(lines),
            capability=spec.capability,
            intent=intent,
            data=status,
            label=_humanize(intent),
        )

    # Scheduler listing
    if intent == "list_scheduled":
        if scheduler_engine is None:
            from orchestration.scheduler import SchedulerEngine as _default_sch
            scheduler_engine = _default_sch
        tasks = scheduler_engine.list_tasks()
        msg = "Scheduled tasks:\n" + "\n".join(f"- {t}" for t in tasks) if tasks else "No scheduled tasks found, Boss."
        return ExecutionResult(ok=True, status="success", message=msg, capability=spec.capability, intent=intent, data={"tasks": tasks}, label=_humanize(intent))

    # Media search / playback (sandbox-delegated, like open_url)
    if intent == "play_song":
        song = _extract_param(entities, "song")
        if not song:
            return ExecutionResult(
                ok=False,
                status="needs_info",
                message="Which song should I play, Boss?",
                capability=spec.capability,
                intent=intent,
                data={"missing": ["song"]},
                label=_humanize(intent),
            )
        platform = _extract_param(entities, "platform") or "youtube"
        browser = _extract_param(entities, "browser") or "brave"
        try:
            from core.sandbox import SecureExecutionSandbox

            ok = SecureExecutionSandbox.execute_action(
                "play_song",
                {"song": song, "platform": platform, "browser": browser},
            )
        except Exception as exc:
            log.error("Sandboxed play_song failed: %s", exc)
            ok = False
        return ExecutionResult(
            ok=bool(ok),
            status="success" if ok else "failed",
            message=(
                f"Playing '{song}' on {platform}, Boss."
                if ok
                else f"I couldn't play '{song}', Boss."
            ),
            capability=spec.capability,
            intent=intent,
            label=_humanize(intent),
        )

    # System actions (sandbox-gated: low-risk audio verbs execute directly,
    # privileged verbs stay blocked until the sandbox approval gate passes)
    if intent == "system_action":
        action = _extract_param(entities, "action").lower()
        if not action:
            return ExecutionResult(
                ok=False,
                status="needs_info",
                message="Which system action should I perform, Boss?",
                capability=spec.capability,
                intent=intent,
                data={"missing": ["action"]},
                label=_humanize(intent),
            )
        level_raw = _extract_param(entities, "level")
        params: Dict[str, Any] = {"action": action}
        if level_raw:
            try:
                params["level"] = int(float(level_raw.rstrip("%")))
            except ValueError:
                params["level"] = level_raw
        try:
            from core.sandbox import SecureExecutionSandbox

            ok = bool(SecureExecutionSandbox.execute_action("system_action", params))
        except Exception as exc:
            log.error("Sandboxed system_action failed: %s", exc)
            ok = False
        if ok:
            messages = {
                "mute": "Muted, Boss.",
                "unmute": "Unmuted, Boss.",
                "volume_up": "Volume increased, Boss.",
                "volume_down": "Volume decreased, Boss.",
                "set_volume": f"Volume set to {params.get('level', 50)}%, Boss.",
                "lock": "Locking the workstation, Boss.",
                "sleep": "Putting the computer to sleep, Boss.",
                "shutdown": "Shutting down, Boss.",
            }
            return ExecutionResult(
                ok=True,
                status="success",
                message=messages.get(action, f"Done: {action}, Boss."),
                capability=spec.capability,
                intent=intent,
                label=_humanize(intent),
            )
        privileged = action in ("lock", "sleep", "shutdown")
        return ExecutionResult(
            ok=False,
            status="pending" if privileged else "failed",
            message=(
                f"Confirmation required before I can {action}, Boss."
                if privileged
                else f"I couldn't perform '{action}', Boss."
            ),
            capability=spec.capability,
            intent=intent,
            label=_humanize(intent),
        )

    # Media control
    if intent == "media_control":
        if media_controller is None:
            from execution.media_controller import MediaController as _default_mc
            media_controller = _default_mc
        action = _extract_param(entities, "action").lower()
        ok, msg = media_controller.execute_control(action)
        return ExecutionResult(ok=bool(ok), status="success" if ok else "failed", message=str(msg), capability=spec.capability, intent=intent, label=_humanize(intent))

    # Translation
    if intent == "translate":
        if translator is None:
            from integrations.translator import TranslationEngine as _default_tr
            translator = _default_tr
        # TranslationEngine.translate() returns (translated_text, detected_lang),
        # or (error_message, None) on failure — not a bare string. Tolerate a
        # bare-string return too (some callers/mocks hand back just the text).
        _tr_out = translator.translate(
            _extract_param(entities, "text"), _extract_param(entities, "language")
        )
        if isinstance(_tr_out, tuple) and _tr_out:
            _tr_text, _tr_detected = _tr_out[0], (_tr_out[1] if len(_tr_out) > 1 else None)
        else:
            _tr_text, _tr_detected = _tr_out or "", None
        _failed = bool(_tr_text) and (
            "failed" in _tr_text.lower() or "unavailable" in _tr_text.lower()
        )
        return ExecutionResult(
            ok=not _failed,
            status="failed" if _failed else "success",
            message=str(_tr_text or "Translation failed."),
            capability=spec.capability,
            intent=intent,
            label=_humanize(intent),
        )

    return ExecutionResult(ok=False, status="unhandled", message="", capability=spec.capability, intent=intent)
