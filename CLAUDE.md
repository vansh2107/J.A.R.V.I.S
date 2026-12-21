# CLAUDE.md — Coding Agent Instructions for J.A.R.V.I.S.

This repository is a Windows desktop AI assistant (`jarvis-cognitive-ecosystem` v16.0.0) running as a single-process Python application with an embedded FastAPI web dashboard, a Tkinter HUD, optional screen automation (`vision/`), an optional Android WebSocket bridge (`FRIDAY/`), and an embedded cognitive companion subsystem (`veronica/`).

Always read the relevant docs before editing:
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — actual current system topology, subsystems, and known structural debt
- [docs/DATA_FLOW.md](docs/DATA_FLOW.md) — actual request, proactive, and shutdown lifecycles
- [docs/MODULES.md](docs/MODULES.md) — module ownership, active vs legacy `modules/` shadows vs `environment_awareness/` stubs
- [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md) — event bus, conversation bus, dashboard HTTP/WS, sandbox, AI provider, and Google contracts
- [docs/DEVELOPMENT_RULES.md](docs/DEVELOPMENT_RULES.md) — engineering constraints and forbidden patterns
- [docs/TESTING.md](docs/TESTING.md) — test execution, mocking conventions, Ruff CI checks
- [docs/CHANGELOG.md](docs/CHANGELOG.md) — architectural change history

## Key Commands (Windows PowerShell)

Use `;` (not `&&`) in PowerShell 5.1.

```powershell
# Launch JARVIS (opens CLI + dashboard at http://127.0.0.1:8080/dashboard/chat)
start_jarvis.bat
# Direct launch (supports --run "<cmd>" and --no-voice)
python jarvis.py

# Run full test suite (flat top-level imports via tests/conftest.py)
pytest --tb=short -q
# Run targeted tests
pytest tests/test_security_authorization.py -v --tb=short

# Run exact CI lint + format checks
ruff check event_bus.py config.py core/sandbox.py core/prompt_registry.py core/dialogue_state.py core/ecosystem_events.py tests/
ruff format --check tests/
# Catch undefined names across the entire repo
ruff check --select F821 .

# Syntax check (mirrors CI compile-check job)
python -m compileall -q .
```

## Critical Codebase Invariants

1. **Flat top-level imports:** Packages are imported directly from the repo root (e.g., `from event_bus import bus`, `from core.sandbox import SecureExecutionSandbox`). `tests/conftest.py` inserts the repo root onto `sys.path`.
2. **`config.py` vs `cv2` shadowing:** `pyautogui` → `pyscreeze` → `cv2` can shadow the root `config.py` when imported in isolation. Import `config` early if a test hits `CommandParser` or `pyautogui` (see `tests/test_whatsapp_routing.py`).
3. **Two distinct buses — keep them separate:**
   - `event_bus.py` (`bus` singleton): internal telemetry, priority pub/sub, persisted to `logs/event_history.jsonl` (rotated at 20,000 lines, keeping 10,000).
   - `core/conversation_bus.py` (`conversation_bus` singleton): user-facing chat turns, typing indicator, and online/offline status only. Never send internal logs or VERONICA events here.
4. **Tiered sandbox authorization (`core/sandbox.py`):**
   - `jarvis.py` installs a default-deny handler (`lambda act, p: False`). Never replace it with an unconditional `return True`.
   - Reversible audio verbs (`mute`, `unmute`, `volume_up`, `volume_down`, `set_volume`) execute without a confirmation prompt.
   - `lock`, `sleep`, `shutdown`, `close_app`, and any unknown action require a single-use approval token (`SecureExecutionSandbox.issue_approval_token(...)`) bound to the exact `(action_type, params)` via `continuity_engine.propose_action(...)`.
   - Headless `--run` mode (`_headless = True`) denies privileged actions outright.
5. **Active vs legacy paths:** Active OS execution lives in `execution/`, routing in `cognition/`, Google APIs in `integrations/google/`. Several files in `modules/` (`behavior.py`, `executor.py`, `routine.py`, `search.py`, etc.) are legacy shadows — do not edit or add features there. See `docs/MODULES.md`.
6. **Secrets & runtime files:** Never read, print, or commit `.env` or `integrations/google/secrets/`. Runtime data lives in lowercase `logs/` (gitignored).
7. **Stop running instances before changing runtime I/O:** Check for live `python jarvis.py` processes before modifying log rotation, DB files, or dashboard ports.

## Mandatory 10-Step Coding Workflow

1. Read the relevant `docs/` files first.
2. Inspect every file you plan to edit completely before making changes.
3. Respect existing module boundaries — do **not** add new imports of `jarvis.py` from other modules.
4. Avoid unrelated edits, drive-by reformatting, or speculative refactors.
5. Preserve existing working functionality and any uncommitted user WIP in the working tree.
6. Add focused regression tests for every bug fix or behavior change.
7. Update `docs/` when architecture, contracts, execution flows, or rules change.
8. Run the relevant `pytest` tests and `ruff check` on touched files (plus `ruff check --select F821 .` when changing imports/typing).
9. Review `git diff` carefully before reporting completion.
10. Report exact files changed, reasons, commands executed, real pass/fail results, and remaining risks.
