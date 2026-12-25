# J.A.R.V.I.S. — Actual API & Runtime Contracts

> Documents the interfaces that callers currently depend on.

## 1. Internal Event Bus (`event_bus.py`)

- **Singleton:** `from event_bus import bus, Event, EventPriority`
- **Event envelope (`Event` dataclass):**
  - `event_type: str` — normalized to canonical snake_case via `core.ecosystem_events.canonical_topic()` (legacy PascalCase and `env.*` aliases accepted)
  - `payload: Dict[str, Any]`
  - `event_id: str` (UUID4), `timestamp: float`, `source_agent: str`, `priority: EventPriority` (`CRITICAL=0` .. `BACKGROUND=4`)
  - `correlation_id: Optional[str]`, `session_id: Optional[str]`, `subsystem: str` (`Subsystem.JARVIS.value` default)
- **Methods:** `subscribe(event_type, callback, handler_order=100)`, `unsubscribe(event_type, callback)`, `publish(event_or_name, payload=None, priority=MEDIUM, ...) -> event_id`, `set_async_loop(loop)`, `replay(correlation_id) -> List[Event]`, `shutdown(wait=False, timeout=5.0)`.
- **Callback forms:** Accepts `(event: Event)` or legacy `(event_type: str, payload: dict)`.
- **Rotation:** Seeded from existing `logs/event_history.jsonl` line count at startup; atomically trims to 10,000 lines once count reaches 20,000 (`_EVENT_LOG_MAX_LINES`).

## 2. Conversation Bus (`core/conversation_bus.py`)

- **Singleton:** `from core.conversation_bus import conversation_bus`
- **Turn payloads:**
  - User turn: `{"role": "user", "text": str, "ts": float}` (2.0s duplicate suppression)
  - Assistant turn: `{"role": "jarvis", "text": str, "ts": float}`
  - Typing indicator (not stored in history): `{"role": "typing", "on": bool, "ts": float}`
  - Status line (not stored in history): `{"role": "status", "text": str, "ts": float}`
- **Methods:** `publish_user(text)`, `publish_jarvis(text)`, `publish_typing(on)`, `publish_status(text)`, `subscribe(cb)`, `unsubscribe(cb)`, `recent(n=50) -> List[Dict]`.

## 3. Dashboard HTTP & WebSocket API (`dashboard/manager.py`)

Default bind: `127.0.0.1:8080` (configurable via `DASHBOARD_HOST`; falls back through ports `8080–8089`). **Unauthenticated** — bind to `0.0.0.0` only on a trusted LAN.

| Method / Proto | Path | Purpose / Contract |
|---|---|---|
| `GET` | `/dashboard/` | Operational HUD HTML (`dashboard/static/index.html`) |
| `WS` | `/dashboard/ws` | Operational telemetry snapshots (`{"type": "full_snapshot"\|"state_update", "data": ...}`) broadcast every 1.0s via FastAPI lifespan |
| `GET` | `/dashboard/chat` | Conversation console HTML (`dashboard/static/chat.html`) |
| `WS` | `/dashboard/chat/ws` | Replays last 50 turns from `conversation_bus`, sends online status, streams live turns |
| `POST` | `/dashboard/chat/send` | Body: `{"text": str}` → returns `{"ok": true}` or `{"ok": false, "error": str}`; dispatches `engine.handle_command(text)` on daemon thread |
| `GET` | `/dashboard/status` | Live health snapshot: `{"time", "clock", "date", "uptime", "state", "services": {dashboard, event_bus, gmail, calendar, browser, environment, veronica}}` |
| `POST` | `/dashboard/voice/toggle` | Toggles `voice_manager.toggle_continuous()` → `{"ok": bool, "listening": bool}` |
| `GET` | `/dashboard/voice/status` | Returns `{"ok": bool, "listening": bool}` |

Service status states in `/dashboard/status`: `INITIALIZING`, `ONLINE`, `OFFLINE`, `DEGRADED`, `AUTHENTICATION_REQUIRED`, `ERROR`, `SHUTTING_DOWN`.

## 4. Secure Execution Sandbox (`core/sandbox.py`)

- `SecureExecutionSandbox.compile_intent(intent_data: dict) -> (intent_name: str, clean_params: dict)` — returns `("none", {})` for unregistered intents or invalid `system_action` verbs.
- `SecureExecutionSandbox.validate_action(action_type: str, params: dict) -> bool` — enforces whitelist, regex, URL validator, and shell metacharacter ban.
- `SecureExecutionSandbox.requires_approval(action_type: str, params: dict) -> bool`:
  - `False`: `open_app`, `open_url`, `play_song`, `screenshot`, and `system_action` verbs in `_LOW_RISK_SYSTEM_VERBS` (`mute`, `unmute`, `volume_up`, `volume_down`, `set_volume`).
  - `True` (fail closed): `close_app`, `system_action` verbs `lock`/`sleep`/`shutdown`, and any unknown/unregistered action.
- `SecureExecutionSandbox.issue_approval_token(action_type, params, ttl=120.0) -> str` — single-use token bound to canonical JSON of `params` + `action_type`.
- `SecureExecutionSandbox.execute_action(action_type, params, *, approval_token=None) -> bool` — raises `SecurityPolicyError` on validation failure; blocks privileged actions unless a valid single-use token is consumed or `_approval_callback(action_type, params)` returns truthy.
- `SecureExecutionSandbox.is_safe_path(target_path, policy=None) -> bool` — resolves symlinks/`.lnk` targets, validates against trust zones (`WORKSPACE_ROOT`, `Program Files`, `AppData`, `Start Menu`, `Desktop`, `Documents`, `Downloads`, `SYSTEM_WINDOWS` whitelist).
- `BrowserLaunchValidator.validate_url(url) -> (bool, Optional[str])` — allows `http`, `https`, `mailto`; blocks dangerous shell metacharacters (allows `&` in query string).

## 5. Multi-Provider AI Router (`core/ai_providers.py`)

- `chat_completion(messages, *, temperature=0.7, max_tokens=None, timeout=15.0, vision=False) -> Optional[Dict[str, Any]]`
  - Text priority order from `AI_PROVIDER_ORDER` env var (default: `nvidia,groq,xai,freeai`).
  - Vision priority order: `AI_VISION_PROVIDER_ORDER` when set; otherwise configured vision-preferred providers (FreeAI.com) first, then the text order.
  - Skips providers without keys or in 60s cooldown.
  - Fails over + cools down on network errors, invalid JSON, HTTP `404` (missing/retired model), HTTP `{402, 408, 429, 500, 502, 503, 504}`, and HTTP `400` whose body contains transient markers (`degraded`, `unavailable`, `overloaded`, `cannot be invoked`, `try again later`).
  - Does **not** fail over on deterministic schema HTTP `400`.
  - Returns raw OpenAI-compatible JSON dict on success, or `None` if all providers fail.
- `available_providers(vision=False) -> List[(provider_id, api_key, endpoint, model)]`
- `vision_available(probe=True) -> bool` — 1×1 PNG probe cached for 120s.

## 6. Dialogue Continuity (`core/dialogue_continuity.py`)

- `continuity_engine.propose_action(text, intent, on_accept, payload=None, ttl=120.0, proposal_id=None) -> ConversationProposal`
  - `on_accept(proposal) -> (success: bool, feedback: str)`.
- `continuity_engine.resolve_and_execute(user_input) -> Optional[(bool, str)]`
- `continuity_engine.set_awaiting_input(question, ttl=300.0)` / `take_awaiting_reply(text) -> Optional[str]`
- `continuity_engine.record_turn(speaker, text, intent=None)` / `record_assistant_turn(text, kind="chat")` / `recent_history(limit=10)`
- Passing `persistence_path=":memory:"` (or any path without a directory) disables disk persistence for tests.

## 7. Google Workspace Facade (`integrations/google/service.py`)

- **Singleton:** `google_services` (`GoogleServices`).
- **Contract:** Every speakable method catches exceptions and returns a human-readable string (naming `GoogleAuthError.reason` when consent expired/revoked). Structured helpers (`list_unread_items`, `contacts_search_items`) return `[]` on failure; `unread_email_count` returns `None`.
- **Auth (`integrations/google/auth.py`):** `get_credentials(scope_key)`, `get_service(scope_key, api, version)`. Raises `GoogleAuthError` on missing credentials or revoked tokens when `GOOGLE_INTERACTIVE_AUTH` is not truthy.

## 8. Prompt Registry (`core/prompt_registry.py`)

- Singleton backed by `config/prompts/prompts.json`.
- `get_prompt_meta(key) -> dict`, `format_prompt(key, variables, fallback_template=None) -> str`, `estimate_token_count(text) -> int`.

## 9. Vision Subsystem (`vision/`)

- **Entry point:** `jarvis.py` Layer -0 routes `vision …` commands to a lazily-constructed `VisionAgent(voice_enabled=False, hud=shared_hud, approver=self._vision_approve)`; stop phrases `stop vision` / `vision stop` / `vision off` call `agent.stop()` and drop the agent reference.
- `VisionAgent.handle_command(command) -> str` — dispatches stop phrases, `live [task]`, analysis triggers (`ANALYSIS_TRIGGERS`), otherwise `run_task()`.
- `VisionAgent.run_task(task)` — bounded plan/act loop (`Config.MAX_TASK_STEPS`, default 20); honours `_stop_event` and mid-task `_task_override` (set by `parse_instruction_update()` on live corrections).
- `VisionAgent.parse_instruction_update(text) -> (kind, Optional[str])` — `kind ∈ {"stop", "replace", "none"}`; cue words `okay wait|ok wait|hold on|wait|actually|no`.
- `VisionAgent.start_live(initial_task=None)` — idempotent capture thread + daemon listener loop; listener turns are skipped while `core.speech_engine` is speaking.
- `ActionExecutor(approver=None)` — gated actions (`close_app`, `close_window`, `minimize_window`) fail closed without an approver; approved via `grant_approval(action, params)` (single-use) or the injected callable, then executed through `SecureExecutionSandbox.execute_action()` with a token from `issue_approval_token()`.
  - `minimize_window` with a named target (`name` / `target` / `app` param) routes to `execution.system_actions.SystemActions.manage_windows("minimize", target)` and matches by window title or process name. Without a name it falls back to the active-window keyboard path (`Win+Down ×2`), which reports `Minimised active window (Win+Down x2)`.
  - `open_app` for a **native Windows app** (`claude`, `vscode`, `notepad`, `word`, `excel`) uses `_launch_via_taskbar_search()`: it locates the taskbar Search button via UIAutomation (`auto.ButtonControl(AutomationId="SearchButton", searchDepth=12)`), moves the mouse to the button's bounding-rectangle centre, clicks, types the app name and presses Enter. If the taskbar path is unavailable it falls back to the sandbox `open_app` action, then to a Win-key search sequence.
  - `open_app` for a **URL-mapped app** (`youtube`, `chatgpt`, `gemini`, `github`, `gmail`, `google`) keeps the existing sandbox URL path.
- **Coordinate contract:** all screen coordinates are **physical pixels** used directly. Importing `pyautogui` makes the process system-DPI-aware (`SetProcessDPIAware()`), so `pyautogui.size()`, `moveTo()`, `click()` and `mss` captures all share the physical-pixel space. `ActionExecutor._detect_dpi_scale()` returns `1.0` when the process is DPI-aware and only falls back to a raw DPI ratio when genuinely unaware — the agent never divides coordinates by a scale factor in the DPI-aware case.
- **`click_element` is a locate-and-click marker:** `ActionExecutor.execute("click_element", …)` returns the string `FIND_AND_CLICK:<description>`; `VisionAgent.run_task()` intercepts that prefix and calls `_two_pass_click(description)`, which re-screenshots with a grid overlay, asks the brain for fine-grained coordinates, and clicks the resolved physical-pixel point. The verify pass converts the same marker form.
- **Unicode-safe typing:** `_type()` uses `pyautogui.typewrite()` for ASCII text and falls back to `pyperclip.copy()` + `Ctrl+V` paste when the text raises `UnicodeEncodeError`.
- **Not-found recovery:** after two consecutive results containing an element-not-found marker, the agent injects a `[SYSTEM]` strategy-change hint into the `task_actions` list passed back to the planner, so the next plan tries a different approach instead of repeating the same locate.
- `ScreenMonitor(interval=Config.SCREEN_CAPTURE_INTERVAL)` — background `mss` capture; `capture_fresh()`, `get_latest_with_grid()` (50 px grid overlay), `wait_for_first_capture(timeout)`, `close()`; publishes `screen_context_changed` on `event_bus` every 20th capture.
- `AIBrain` — `plan_next_action()`, `find_element()`, `analyze_screen()` via `core.ai_providers.chat_completion(..., vision=True)` (FreeAI.com `deepseek-v4.1-flash-1214` preferred, NVIDIA/Groq multimodal fallbacks; `find_element` requests 1024 tokens so reasoning-routed providers return content).
