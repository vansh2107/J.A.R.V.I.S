# VISION: Desktop Perception & Automation Subsystem

## Overview
VISION is JARVIS's screen-aware subsystem. It runs **in-process** (no
separate daemon): `jarvis.py` routes any command starting with `vision `
to `VisionAgent.handle_command()` at `handle_command()` Layer -0. It
combines live screen capture, a multimodal LLM planner, a GUI action
executor, and speech output through the shared HUD/voice stack.

## Command Surface
| Command | Behaviour |
|---|---|
| `vision <task>` | One-shot task: plan-and-execute loop (`vision open spotify`) |
| `vision live [task]` | Real-time mode: continuously listens; executes spoken tasks as they come and accepts mid-task corrections |
| `vision what's on screen` | On-demand screen analysis (also: "read this", "describe the screen", "what do you see", …) |
| `stop vision` / `vision stop` / `vision off` | Stops vision (live loop, capture thread, HUD hooks) |

Mid-task correction example: while a task runs, saying
`okay wait do not click it just minimize this screen and open brave`
is parsed by `VisionAgent.parse_instruction_update()`; the original plan
is replaced with `minimize this screen and open brave` ("Updating
course." is spoken) without restarting the session.

## Modules
1. **`vision/monitor.py` — `ScreenMonitor`:** background capture thread
   (`mss`) at `SCREEN_CAPTURE_INTERVAL` (default 0.8 s). Keeps the latest
   frame, offers `capture_fresh()`, `get_latest_with_grid()` (50 px grid
   overlay for coordinate grounding), `wait_for_first_capture()`, and
   publishes `screen_context_changed` on the event bus every 20th capture.
2. **`vision/ai_brain.py` — `AIBrain`:** multimodal planning via
   `core.ai_providers` (FreeAI.com `deepseek-v4.1-flash-1214` preferred,
   with NVIDIA / Groq multimodal fallbacks). Methods:
   `plan_next_action()`, `find_element()`, `analyze_screen()`.
   Timeouts: 60 s (vision), 30 s (text).
3. **`vision/actions.py` — `ActionExecutor`:** executes the action
   vocabulary (`click`, `right_click`, `double_click`, `type`, `press`,
   `move`, `scroll`, `open_app`, `open_url`, `close_app`,
   `close_window`, `minimize_window`, `close_tab`, `switch_tab`,
   `select_all`, `delete_selection`, `wait`, `screenshot`, `done`,
   `failed`). Ratios and pixels are normalised and clamped to the
   capture resolution. `click_element` is a *locate-then-click* marker
   (`FIND_AND_CLICK:<description>`) handed back to the agent for a
   grounded two-pass click, not a direct action.
4. **`vision/agent.py` — `VisionAgent`:** orchestrator. Task loop
   (max `MAX_TASK_STEPS`, default 20) with a type-verification pass,
   two-pass grounded clicking (grid pass → fine locate), and live mode
   with a daemon listener thread that skips turns while TTS is busy.
   Dispatches `FIND_AND_CLICK:` markers to `_two_pass_click()` and
   injects a `[SYSTEM]` strategy-change hint after two consecutive
   "element not found" results so the planner can change approach.
   All deps injectable (`monitor`, `brain`, `executor`, `listen_fn`,
   `speak_fn`, `approver`) for testing.
5. **`vision/config.py` — `Config`:** reads `NVIDIA_API_KEY` /
   `GROQ_API_KEY` and model overrides from `.env`; `validate()` fails
   fast when no provider key exists.

## Sandbox Integration
Vision actions pass through the **same tiered sandbox** as the rest of
JARVIS (`core/sandbox.py`):

- Reversible verbs (`open_app`, `open_url`, `click`, `type`, …) execute
  directly through `SecureExecutionSandbox.execute_action()`.
- Gated actions (`close_app`, `close_window`, `minimize_window`) require
  explicit user approval. `ActionExecutor` requests it via the approver
  callback; `jarvis.py` wires `_vision_approve()` →
  `continuity_engine.propose_action()` with a single-use approval token
  bound to the exact `(action_type, params)`. **Fail-closed:** no
  approver → the action is blocked.
- Headless `--run` mode denies privileged actions outright.

## Execution Capabilities
**Coordinate space:** all screen coordinates are **physical pixels** used
directly. Importing `pyautogui` makes the process system-DPI-aware
(`SetProcessDPIAware()`), so `pyautogui.size()`, `moveTo()`, `click()` and
`mss` captures all share the physical-pixel space.
`ActionExecutor._detect_dpi_scale()` returns `1.0` in that case and only
falls back to a raw DPI ratio when the process is genuinely unaware.

**Opening a native app:** `open_app` for `claude`, `vscode`, `notepad`,
`word` and `excel` goes through `_launch_via_taskbar_search()` — it finds
the taskbar Search button via UIAutomation
(`uiautomation==2.0.29`, `ButtonControl(AutomationId="SearchButton")`),
moves the mouse to the button's bounding-rectangle centre, clicks, types
the app name and presses Enter. Fallbacks: sandbox `open_app`, then a
Win-key search sequence. URL-mapped apps (`youtube`, `chatgpt`, `gemini`,
`github`, `gmail`, `google`) keep the sandbox URL path.

**Minimising a named app:** `minimize_window` with a `name` / `target` /
`app` param routes to
`execution.system_actions.SystemActions.manage_windows("minimize", target)`
and matches by window title or process name. Without a name it falls back
to the active-window keyboard path (`Win+Down ×2`). The planner prompt
restricts `minimize_window` to explicit "minimize"/"minimise"/"hide"
requests — never as a step in a search, play, open or navigation task.

**Grounded clicking:** `click_element` is a locate-then-click marker, not
a direct action. The executor returns `FIND_AND_CLICK:<description>` and
the agent routes it to `_two_pass_click()` (grid screenshot → fine locate
→ physical-pixel click).

**Recovery:** after two consecutive element-not-found results the agent
injects a `[SYSTEM]` strategy-change hint into the planner's
`task_actions`, so the next step tries a different approach.

**Deterministic search / play pre-routing:** `run_task()` runs
`_try_route_builtin_intent()` before the LLM planning loop, so simple
site-search and play intents never depend on the planner locating an
on-page search bar:

- `search <site> [for <query>]` / `search for <query> on <site>` /
  `look up <query> on <site>` / `find <query> on <site>`
  (`youtube`, `google`, `spotify`, `github`, `reddit`, `wikipedia`,
  `amazon`, `netflix`) → `open_url` with the site's search-results URL
  (`_SITE_SEARCH_URLS`), or its home URL when no query is given. A
  trailing `in/on/with/using <browser>` qualifier selects the browser
  (default `brave`). The result is returned directly without consulting
  the planner.
- `play <song|video title>` → opens
  `https://www.youtube.com/results?search_query=<song>` via `open_url`,
  then replaces the task with `_refine_play_task()` ("Click the video
  titled '<song>' in the YouTube search results ... Do NOT minimize any
  window.") so the planner only picks the matching result. Anaphoric
  targets (`it`, `that`, `this`, `music`, `song`) are left to the
  screen-aware planner.
- `switch to <app>` / `focus <app>` / `go to <app>` /
  `bring <app> to front` → `focus_app(name="<app>")` via the executor,
  but only when `<app>` matches a known alias in `_FOCUS_APP_ALIASES`
  (browsers, common desktop apps). Unknown targets like "my email" fall
  through to the LLM planner. `go to <site>` where `<site>` is in the
  URL table opens the site's home URL instead of focusing.
- **Clause splitting** (`_split_command_clauses`): compound commands
  joined by `and`, `then`, `also`, `plus`, or `after that` are split
  into individual clauses **only when the text after the connector
  begins with an action verb** (`play`, `search`, `switch`, `focus`,
  `open`, etc.). This prevents song titles like "rock and roll" or
  queries like "cats and dogs" from being broken mid-phrase. Clauses
  are executed sequentially in order, so
  `switch to brave and search youtube` deterministically focuses Brave
  first, then opens the YouTube URL — no LLM planner involved. Each
  clause is routed through `_route_single_intent`; unmatched clauses
  fall through to the normal planner loop.

**Unicode typing:** ASCII uses `pyautogui.typewrite()`; text that raises
`UnicodeEncodeError` falls back to `pyperclip.copy()` + `Ctrl+V` paste.

## Data Flow
```mermaid
sequenceDiagram
    participant U as User (voice/text)
    participant J as jarvis.py Layer -0
    participant A as VisionAgent
    participant M as ScreenMonitor (mss)
    participant B as AIBrain (Groq/NVIDIA)
    participant E as ActionExecutor
    participant S as SecureExecutionSandbox

    U->>J: "vision click on the save button"
    J->>A: handle_command(task)
    loop until DONE/FAILED or stop event
        A->>M: capture_fresh()
        A->>B: plan_next_action(screenshot)
        B-->>A: {action, params}
        A->>E: execute(action, params)
        E->>S: execute_action(action_type, params[, token])
        S-->>E: ok / approval required
    end
    A-->>U: result spoken via shared voice stack
```

## Live Mode Contract
- `vision live` starts (idempotently) the capture thread plus a daemon
  listener loop; `vision live open brave` also kicks off an initial task.
- Each listened utterance is classified: stop phrase → shut down;
  correction cue (`okay wait`, `actually`, `hold on`, …) → replace the
  running task via `parse_instruction_update()`; otherwise a fresh task
  thread is spawned.
- Listener turns are skipped while speech output is busy to avoid
  hearing JARVIS's own voice.
- `stop vision` works from chat, live listening, or `JarvisEngine`
  shutdown (`JarvisEngine.stop()` calls `_vision_agent.stop()`).

## Constraints & Privacy
Screen frames stay in-process; only the frame plus prompt is sent to the
configured LLM provider over HTTPS. Nothing is recorded to disk except
event-bus telemetry lines. The capture thread is throttled by
`SCREEN_CAPTURE_INTERVAL` to keep CPU overhead low.
