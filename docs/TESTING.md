# J.A.R.V.I.S. — Testing & Verification Guide

## Quick Commands (Windows PowerShell)

```powershell
# Full suite (approx. 530+ tests, ~30s)
pytest --tb=short -q

# Single file or test
pytest tests/test_security_authorization.py -v --tb=short
pytest -k "sandbox" -v --tb=short

# Coverage (mirrors pyproject.toml [tool.coverage.run])
pytest --cov --cov-report=term-missing

# Exact CI lint & format checks (.github/workflows/ci.yml)
ruff check event_bus.py config.py core/sandbox.py core/prompt_registry.py core/dialogue_state.py core/ecosystem_events.py tests/
ruff format --check tests/

# Repo-wide undefined-name check
ruff check --select F821 .

# Syntax compilation check (mirrors CI compile-check job)
python -m compileall -q .
```

*Note: On Windows PowerShell 5.1, chain commands with `;` rather than `&&`.*

## How Tests Are Configured

- `pyproject.toml` sets `testpaths = ["tests"]`, `addopts = ["--strict-markers", "--strict-config", "--tb=short", "-q"]`.
- `tests/conftest.py` adds the repo root to `sys.path` because modules are flat top-level packages.
- Coverage currently tracks `["event_bus", "config", "core"]` with `branch = true`.
- CI (`.github/workflows/ci.yml`) runs:
  1. `pytest -v --tb=short` on `ubuntu-latest` and `windows-latest` (Python 3.12), plus coverage upload on Ubuntu.
  2. `python -m compileall -q .` on Ubuntu.
  3. `ruff check` on the maintained subset (`event_bus.py`, `config.py`, `core/sandbox.py`, `core/prompt_registry.py`, `core/dialogue_state.py`, `core/ecosystem_events.py`, `tests/`) and `ruff format --check tests/`.

## Isolation & Mocking Conventions

- **Never hit live APIs in unit tests.** Mock `core.ai_providers.chat_completion`, `integrations.google.*`, `shutil.disk_usage`, `subprocess.Popen`, and `execution.system_actions.SystemActions`.
- **Never write to real `logs/` files.** Use pytest's `tmp_path` fixture (e.g., `EventBus(log_file=str(tmp_path / "event_history.jsonl"))`) or `DialogueContinuityEngine(persistence_path=":memory:")`.
- **Sandbox approval handler cleanup:** Always reset `SecureExecutionSandbox.set_approval_handler(None)` in a `finally:` block or use `monkeypatch.setattr` so tests never leak approval state.
- **Conversation bus tests:** Patch `core.conversation_bus.conversation_bus` with a fresh `ConversationBus()` instance (or `unsubscribe()` in cleanup).
- **Dashboard tests:** Use `fastapi.testclient.TestClient(mgr.app)` as a context manager (`with TestClient(...)`) so the FastAPI lifespan runs cleanly.
- **Importing `CommandParser` / `pyautogui`:** Import `config` before `cognition.command_parser` if running in an environment where `cv2` can shadow `config.py` (see `tests/test_whatsapp_routing.py`).

## Current Regression Test Inventory

| Area | Test File(s) |
|---|---|
| Security & tiered sandbox | `test_security_authorization.py`, `test_sandbox_and_router_fixes.py`, `test_sandbox_play_song.py`, `test_sandbox_url.py` |
| Phase 0 runtime bugfixes | `test_phase0_bugfixes.py` |
| Dashboard & voice | `test_dashboard_lifecycle.py`, `test_voice_toggle.py`, `test_conversation_bus.py` |
| Event bus & rotation | `test_event_bus.py`, `test_event_bus_rotation.py`, `test_ecosystem_events.py` |
| Dialogue & continuity | `test_dialogue_state.py`, `test_continuity_and_search_nav.py`, `test_continuity_regressions.py`, `test_continuity_short_replies.py`, `test_yes_continuity.py`, `test_confirm_phrases.py` |
| Routing & commands | `test_command_coverage.py`, `test_nl_commands.py`, `test_reasoning_not_search.py`, `test_speech_routing_fixes.py`, `test_whatsapp_routing.py`, `test_shutdown_and_browser_routing.py`, `test_truthful_execution_and_nvidia.py` |
| Integrations & prompts | `test_google_integrations.py`, `test_anticipation.py`, `test_automation_confirmation.py`, `test_prompt_registry.py` |

## Adding Tests for Every Change

- Bug fixes: add a test that fails before the fix and passes after.
- Security changes: test fail-closed behavior, token expiry, replay rejection, and param mismatch.
- Always run `ruff format tests/` or `ruff format --check tests/` after editing/adding test files so CI passes.
