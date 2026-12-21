# J.A.R.V.I.S. — Development Rules

Concrete rules for changing this codebase safely without increasing architectural debt.

## Hard Rules (Must Not Violate)

1. **Never auto-approve privileged actions.** Do not replace `jarvis.py`'s default-deny sandbox handler with `return True`, and do not bypass `SecureExecutionSandbox.requires_approval()` for `lock`, `sleep`, `shutdown`, `close_app`, or new destructive actions.
2. **Never add new imports of `jarvis.py`.** 25 modules already import `jarvis` lazily. If a module needs to speak or report status, accept a callback parameter or publish to `core/conversation_bus.py` / `event_bus.py`.
3. **Keep `event_bus` and `conversation_bus` strictly separated.** Only user-facing dialogue, typing state, and online/offline status belong on `conversation_bus`.
4. **Never commit secrets or runtime state.** Keep `.env`, `integrations/google/secrets/`, and `logs/` out of Git. Check `git status` before committing.
5. **Never add features to legacy `modules/` shadow files** (`behavior.py`, `executor.py`, `routine.py`, `search.py`, `ai.py`, `media.py`, `parser.py`, `system.py`, `whatsapp.py`). Put new logic in the active package listed in `docs/MODULES.md`.
6. **Never use bare `except:` or silent `except Exception: pass` in new code.** Catch specific exceptions and log at an appropriate level (`logging.debug`/`warning`/`error`).
7. **Never use `input()` inside command handlers or sandbox callbacks.** `handle_command()` runs on CLI, web HTTP, voice, HUD, and headless `--run` threads. Use `continuity_engine.propose_action()` for interactive confirmations.
8. **Never call `subprocess` with `shell=True`.** Use argument lists and validate targets via `core/sandbox.py`.
9. **Preserve existing uncommitted WIP.** Check `git status` and `git diff --stat` before starting work; do not reset, stash, or revert changes you did not make.
10. **Match `config.py` / `cv2` safety in tests.** If a test imports `cognition.command_parser` or `pyautogui` in isolation, import `config` first if needed to prevent `cv2` shadowing.

## Style & Quality Expectations

- Target Python `>=3.10` (CI runs Python `3.12`), line length `110` (`pyproject.toml`).
- Use `from __future__ import annotations` in new modules and keep imports cleanly sorted (Ruff `I001`).
- Keep files ending with a trailing newline (`W292`).
- Prefer `logging.getLogger(...)` over `print()` for diagnostics (terminal is reserved for logs by default; conversation lives on `/dashboard/chat`).
- When reading environment variables, document them in `.env.example` and resolve repo-root paths via `Path(__file__).resolve()` instead of assuming CWD.
- Prefer cohesive modules over both god classes and excessive micro-files.
- Keep `ruff check --select F821 .` clean (zero undefined names across the entire repo).

## Commit & Change Discipline

- One logical change per branch/commit (do not mix bug fixes, formatting sweeps, and architecture refactors).
- Always run relevant pytest files + Ruff checks + `git diff` review before reporting work complete.
- Update `docs/CHANGELOG.md` and affected `docs/*.md` files when behavior, contracts, or module ownership changes.
