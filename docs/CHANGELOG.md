# J.A.R.V.I.S. — Architectural Changelog

Tracks significant architectural, security, lifecycle, and maintainability changes.

## [Unreleased] — Stabilization Sprint (Phase 0 & Phase 1)

*Base commit: `cb3df80` (`main`, ahead 6 of `origin/main`). Uncommitted user WIP preserved intact.*

### Security (Task 0.1)
- Replaced unconditional `return True` sandbox approval callback in `jarvis.py` with default-deny (`lambda act, p: False`).
- Added tiered authorization to `core/sandbox.py`:
  - `requires_approval()` classifies reversible audio verbs (`mute`, `unmute`, `volume_up`, `volume_down`, `set_volume`) as low-risk (no multi-turn prompt).
  - High-risk verbs (`lock`, `sleep`, `shutdown`), `close_app`, and any unknown action fail closed and require either an explicit handler or a single-use approval token (`issue_approval_token` / `_consume_approval_token`, 120s TTL, bound to exact canonical `action_type` + `params`).
  - Interactive confirmation in `jarvis.py` uses `continuity_engine.propose_action(...)` (works across CLI, Web Chat, Voice, HUD without blocking `input()`).
  - Headless `--run` mode sets `_headless = True` and denies privileged actions outright.
- Fixed `FRIDAY/friday_core/config.py` `_root_dir` resolution (`_this_dir.parent.parent`) so it reads the repository root `.env` and writes logs to root `logs/` instead of `FRIDAY/.env` / `FRIDAY/logs/`.
- Added regression suite `tests/test_security_authorization.py`.

### Correctness Bugs (Task 0.2)
- Removed duplicate `else:` branch calling `ChatManager.generate_ai_response()` twice in `jarvis.py` realtime fallback.
- Removed unreachable duplicate `return` in `jarvis.py` (`list scheduled`).
- Fixed headless `--run` mode to call `_jarvis.stop()` in `finally:` before `sys.exit(0)`.
- Fixed `F821` undefined-name bugs: added missing `import logging` in `vision/actions.py` and missing `Optional` imports in `veronica/di.py` and `veronica/logging.py`. Repo-wide `ruff check --select F821 .` now passes with 0 errors.
- Fixed `core/startup_guard.py` `_guarded_jarvis_say()` signature to accept and forward `voice: str = "male"`.
- Added regression suite `tests/test_phase0_bugfixes.py`.

### Dashboard & Lifecycle (Task 0.3)
- Fixed `dashboard/static/index.js` WebSocket URL from `/ws` to `/dashboard/ws` (matches FastAPI `APIRouter(prefix="/dashboard")`).
- Moved `bridge.start_broadcasting()` / `stop_broadcasting()` into FastAPI `lifespan` in `dashboard/manager.py` so the broadcast task attaches to uvicorn's live asyncio loop instead of failing silently before startup.
- Updated `dashboard/manager.py` `stop()` to unsubscribe from `conversation_bus`, set `uvicorn.Server.should_exit = True`, and join the server thread (timeout 3s). Cleared `_broadcast_task` in `dashboard/bridge.py`.
- Added regression suite `tests/test_dashboard_lifecycle.py`.

### Log Rotation & `.gitignore` (Task 0.4)
- Updated `event_bus.py` to seed `_event_log_lines` from the existing JSONL file on initialization, guard appends/rotation with a per-instance lock, and rotate atomically via temp file + `os.replace()` so rotation actually triggers across restarts.
- Added lowercase `logs/` runtime entries (`proactive_learning.json`, `veronica.db-shm`, `veronica.db-wal`, `snapshots.json`, `*.tmp`, etc.) to `.gitignore` while preserving legacy `Logs/` entries.
- Added regression suite `tests/test_event_bus_rotation.py`.

### CI Lint Cleanup (Task 0.5)
- Fixed all 45 Ruff errors on the CI lint target (`event_bus.py`, `config.py`, `core/sandbox.py`, `core/prompt_registry.py`, `core/dialogue_state.py`, `core/ecosystem_events.py`, `tests/`), including removing two unused local variables in `tests/test_sandbox_and_router_fixes.py`.
- Formatted `tests/` with `ruff format tests/` so `ruff format --check tests/` passes cleanly.

### Permanent Engineering Documentation (Phase 1)
- Added `CLAUDE.md` and `GEMINI.md` with verified commands, invariants, and 10-step agent workflow.
- Rewrote `docs/ARCHITECTURE.md` to reflect the actual implementation.
- Added `docs/DATA_FLOW.md`, `docs/MODULES.md`, `docs/API_CONTRACTS.md`, `docs/DEVELOPMENT_RULES.md`, `docs/TESTING.md`, and `docs/CHANGELOG.md`.

## [Pre-Stabilization Baseline] — `cb3df80`
- Fix shutdown lifecycle, early dashboard, Google auth, Brave routing.
- Earlier notable milestones: NL command rescue (`cognition/command_intent.py`), Google Workspace integrations (`integrations/google/`), multi-provider AI routing (`core/ai_providers.py`), web chat console (`core/conversation_bus.py`, `/dashboard/chat`), continuous voice toggle (`modules/voice_input.py`).
