# GEMINI.md — Gemini / Antigravity Instructions for J.A.R.V.I.S.

This repository is **J.A.R.V.I.S.** (`jarvis-cognitive-ecosystem` v16.0.0), a Windows desktop AI assistant built as a single-process Python application with FastAPI dashboard, Tkinter HUD, voice input/output, Google Workspace integrations, `vision/`, `FRIDAY/`, and `veronica/`.

## Environment Notes (Windows / Antigravity)

- Shell is **Windows PowerShell 5.1**: do not use `&&` or `||` (use `;` and check `$LASTEXITCODE`).
- Do not assume POSIX utilities (`grep`, `head`, `tail`, `rm -rf`). Use PowerShell cmdlets or Python one-liners.
- Python test runner: `pytest` (ensure the environment with `pytest` and `ruff` is active; check `Get-Command pytest, ruff` if needed).
- Repository root is `c:\testing\JARVIS` (flat top-level module layout; no `src/` directory).

## Documentation Map (Read Before Editing)

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — actual current topology, subsystems, and structural constraints
- [docs/DATA_FLOW.md](docs/DATA_FLOW.md) — verified request, proactive, and shutdown lifecycles
- [docs/MODULES.md](docs/MODULES.md) — real ownership table (active vs legacy shadows vs stubs)
- [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md) — actual runtime contracts and HTTP/WS routes
- [docs/DEVELOPMENT_RULES.md](docs/DEVELOPMENT_RULES.md) — rules and forbidden patterns
- [docs/TESTING.md](docs/TESTING.md) — how to run, mock, and verify tests and Ruff checks
- [docs/CHANGELOG.md](docs/CHANGELOG.md) — architectural change log

## Key Verification Commands

```powershell
pytest --tb=short -q
ruff check event_bus.py config.py core/sandbox.py core/prompt_registry.py core/dialogue_state.py core/ecosystem_events.py tests/
ruff format --check tests/
ruff check --select F821 .
python -m compileall -q .
```

## Non-Negotiable Rules

1. **Preserve user WIP:** Always inspect `git status` and `git diff --stat` first. Never reset, stash, discard, overwrite, or commit uncommitted work without explicit user approval.
2. **Never auto-approve privileged actions:** `core/sandbox.py` enforces tiered authorization (`_LOW_RISK_SYSTEM_VERBS` allowed; `lock`, `sleep`, `shutdown`, `close_app`, and unknown actions fail closed unless given a valid single-use approval token or explicit handler). `jarvis.py` installs a default-deny callback (`lambda act, p: False`).
3. **Keep the two buses separate:** `event_bus.py` = internal telemetry (`logs/event_history.jsonl`, auto-rotated across restarts). `core/conversation_bus.py` = user-facing chat/typing/status only.
4. **No new back-imports into `jarvis.py`:** 25 existing modules already import back into `jarvis.py` lazily; do not add a 26th.
5. **Respect active vs legacy directories:** Do not add features to legacy `modules/` shadow files or assume `environment_awareness/` stub engines are active logic. Verify callers in `docs/MODULES.md`.
6. **Protect secrets & runtime data:** Never expose or commit `.env`, `integrations/google/secrets/`, or `logs/`.

## Mandatory 10-Step Workflow

1. Read the relevant `docs/` files before planning.
2. Inspect affected files completely before editing.
3. Respect module boundaries and avoid new upward/back imports.
4. Keep changes minimal and avoid unrelated edits.
5. Preserve existing working integrations and behavior.
6. Add focused regression tests for every fix or behavior change.
7. Update `docs/` when architecture, contracts, or flows change.
8. Run relevant `pytest` tests, `ruff check` on touched files, and `ruff format --check tests/` if tests changed.
9. Review `git diff` line-by-line before finishing.
10. Report files changed, rationale, exact tests run, actual results, remaining risks, and diff summary.
