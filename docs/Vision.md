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
   `core.ai_providers` (Groq `meta-llama/llama-4-scout-17b-16e-instruct`
   or NVIDIA `nemotron-3.5-super-vl-120b-a12b`). Methods:
   `plan_next_action()`, `find_element()`, `analyze_screen()`.
   Timeouts: 60 s (vision), 30 s (text).
3. **`vision/actions.py` — `ActionExecutor`:** executes the action
   vocabulary (`click`, `right_click`, `double_click`, `type`, `press`,
   `move`, `scroll`, `open_app`, `open_url`, `close_app`,
   `close_window`, `minimize_window`, `close_tab`, `switch_tab`,
   `select_all`, `delete_selection`, `wait`, `screenshot`, `done`,
   `failed`). Ratios and pixels are normalised and clamped to the
   capture resolution; DPI scaling handled via `ctypes`.
4. **`vision/agent.py` — `VisionAgent`:** orchestrator. Task loop
   (max `MAX_TASK_STEPS`, default 20) with a type-verification pass,
   two-pass grounded clicking (grid pass → fine locate), and live mode
   with a daemon listener thread that skips turns while TTS is busy.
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
