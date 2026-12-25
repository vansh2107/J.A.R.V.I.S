# J.A.R.V.I.S. — Actual System Architecture

> This document describes the **actual current implementation** at commit `cb3df80` + Phase 0 stabilization fixes — not a future target architecture.

## Overview

J.A.R.V.I.S. is a single-process, multi-threaded Python desktop AI assistant for Windows (`jarvis-cognitive-ecosystem` v16.0.0) with ~232 non-test Python files (~40k LOC). Despite older descriptions calling it "distributed," all core subsystems run inside the same Python process as daemon threads (with `veronica/` running its own `asyncio` event loop on a dedicated daemon thread, and `dashboard/` running `uvicorn` on its own `asyncio` loop thread).

The system pairs **deterministic local execution** (apps, media, windows, files, weather, Google Workspace commands) with **multi-provider LLM routing** (NVIDIA NIM → Groq → xAI → FreeAI.com, with local Ollama fallback; vision calls prefer FreeAI.com when configured).

## Actual Topology

```mermaid
flowchart TD
    subgraph IFACE["User Interfaces"]
        CLI["Terminal CLI (jarvis.py __main__)"]
        HUD["Tkinter HUD (jarvis_hud.py)"]
        DASH["FastAPI Dashboard (dashboard/manager.py :8080)"]
        CHATUI["dashboard/static/chat.html + index.html"]
        VOICE["modules/voice_input.py (continuous STT)"]
    end

    subgraph CORE["Central Hub (Currently Tightly Coupled)"]
        JARVIS["jarvis.py\nJarvisEngine + handle_command\n~2,620 LOC"]
        BOOT["core/startup_orchestrator.py\n10-stage boot + speech_lock"]
        GUARD["core/startup_guard.py\nboot-time jarvis_say wrapper"]
    end

    subgraph ROUTING["Routing & AI"]
        CI["cognition/command_intent.py\n(deterministic classifier)"]
        CP["cognition/command_parser.py"]
        IR["cognition/intent_router.py\n(LLM intent + Ollama fallback)"]
        CM["interfaces/chat_manager.py"]
        AIP["core/ai_providers.py\nNVIDIA -> Groq -> xAI -> FreeAI (vision: FreeAI first)"]
        PR["core/prompt_registry.py\nconfig/prompts/prompts.json"]
    end

    subgraph EXEC["Execution & Integrations"]
        SBX["core/sandbox.py\nTiered approval + URL/path policy"]
        SYS["execution/system_actions.py"]
        AE["execution/action_executor.py"]
        QA["execution/query_automation.py"]
        LNCH["modules/launcher.py"]
        GOOG["integrations/google/*"]
        VIS["vision/agent.py"]
        FRI["FRIDAY/friday_core/*"]
    end

    subgraph STATE["State, Memory & Buses"]
        EBUS["event_bus.py (bus)\nlogs/event_history.jsonl"]
        CBUS["core/conversation_bus.py\nchat/typing/status only"]
        DSTATE["core/dialogue_state.py"]
        DCONT["core/dialogue_continuity.py\nlogs/continuity_state.json"]
        ACTX["modules/action_context.py"]
        JMEM["memory/persistent_memory.py\nJarvisMemory"]
        PMEM["modules/persistent_memory.py\nSession/habit history"]
        OPMEM["operational_memory/\nlogs/operational_memory.db"]
    end

    subgraph BG["Background Subsystems"]
        CTX["modules/context_engine.py"]
        PRO["modules/proactive_intelligence.py"]
        ENV["environment_awareness/\n6 collectors + ~45 engines"]
        VER["veronica/\nDI + async SQLite logs/veronica.db"]
        HEAL["core/self_healing.py"]
        HLT["health/"]
    end

    CHATUI --> DASH
    DASH -->|raw _jarvis_engine ref| JARVIS
    HUD -->|callback| JARVIS
    VOICE -->|on_result -> handle_command| DASH
    CLI --> JARVIS

    BOOT -.->|deferred imports| JARVIS & ENV & VER & DASH & HLT
    GUARD -.->|monkey-patches jarvis_say| JARVIS

    JARVIS --> CI & CP & IR & CM & SBX & SYS & QA & LNCH & GOOG & VIS & FRI
    JARVIS --> DSTATE & DCONT & ACTX & CBUS & EBUS & JMEM & PMEM
    IR --> AIP & PR
    CM --> AIP
    CM -.->|run_coroutine_threadsafe| VER

    CTX --> EBUS
    ENV --> EBUS
    VER --> EBUS
    HEAL --> EBUS
```

*Dashed lines indicate deferred (in-function) imports or runtime monkey-patching used to avoid top-level circular `ImportError`s.*

## Key Architectural Characteristics

### What Works Well
- **Multi-provider AI failover** (`core/ai_providers.py`): lazy env resolution, priority rotation (NVIDIA → Groq → xAI → FreeAI, FreeAI first for vision via `AI_VISION_PROVIDER_ORDER`/default), cooldowns on transient errors and missing models (HTTP 404), and proper distinction between transient HTTP 400 ("degraded") and schema HTTP 400.
- **Dedicated conversation channel** (`core/conversation_bus.py`): cleanly isolates user/assistant turns from hundreds of internal telemetry events.
- **Centralized Google OAuth** (`integrations/google/auth.py` + `service.py` + `commands.py`): one OAuth client, per-API tokens, actionable `GoogleAuthError`, silent-only background refresh unless `GOOGLE_INTERACTIVE_AUTH=1`.
- **Tiered execution sandbox** (`core/sandbox.py`): URL/path policy enforcement, single-use approval tokens bound to exact `(action_type, params)`, default-deny handler installed by `jarvis.py`.
- **Deterministic command rescue** (`cognition/command_intent.py`): catches imperative commands locally before calling the LLM and rescues misclassified AI output.
- **Universal multi-command planning** (`cognition/execution_planner.py` + `cognition/capability_registry.py`): splits arbitrary N-operation natural-language requests (comma/semicolon/connector/`?` separated, mixed commands and questions) into ordered executable steps dispatched through `ExecutionOrchestrator`; capability handlers delegate privileged/OS actions to `SecureExecutionSandbox`.
- **Isolated `veronica/` subsystem**: own DI container, lifecycle manager, interfaces, and WAL-mode SQLite database (`logs/veronica.db`).

### Known Structural Debt (Not Yet Refactored)
- **Inverted hub (`jarvis.py`):** 25 modules import back into `jarvis.py` via deferred imports, creating a **41-module strongly connected cycle** across combined (top-level + deferred) imports (0 top-level cycles).
- **God modules:** `jarvis.py` (`JarvisEngine`, `handle_command`), `execution/system_actions.py`, `jarvis_hud.py`, `core/self_healing.py`, `modules/proactive_intelligence.py`, `execution/action_executor.py`.
- **Duplicate state & abstractions:**
  - Two conversation histories (`core/dialogue_state.py` and `core/dialogue_continuity.py`) synced manually by `JarvisEngine._record_turn()`.
  - Six confirmation mechanisms (`dialogue_continuity`, `action_ctx`, `WhatsAppIntelligence`, `_pending_task_delete`, `automation_engine.pending_confirmations`, `google.commands`).
  - Two desktop/idle/media pollers (`modules/context_engine.py` vs `environment_awareness/collectors/*`).
  - Two health/recovery layers (`core/self_healing.py` vs `health/`, plus unused `core/lifecycle_manager.py`).
  - Legacy shadow files in `modules/` creating 14 duplicate class names across the repository.
- **Speculative scaffolding:** `environment_awareness/` contains ~45 engines (many 12–25-line stubs) instantiated on every boot; `EnvironmentManager.stop()` only stops 3 of them.
- **Incomplete shutdown wiring:** `JarvisEngine.stop()` stops Vision, `environment_awareness`, `veronica`, `dashboard`, and `event_bus` (and `--run` now calls `stop()` in `finally:`), but `proactive_intelligence`, `context_engine`, `self_healing`, `whatsapp_intelligence`, `youtube_watcher`, `voice_manager`, and `speech_engine` lack unified teardown.
- **Scattered configuration:** 58 environment variables read across 15+ files instead of one typed settings module.

## Runtime Persistence Footprint

| Store | Path | Owner | Notes |
|---|---|---|---|
| Event history | `logs/event_history.jsonl` | `event_bus.py` | Rotated at 20,000 lines (keeps last 10,000); line count seeded at startup |
| Continuity state | `logs/continuity_state.json` | `core/dialogue_continuity.py` | Atomic temp-file replace; stores history + `awaiting_input` |
| Sessions / habits | `logs/sessions.json` | `modules/persistent_memory.py` | Session timeline & resume state |
| Action logs | `logs/logs.json` | `utilities/logger.py` | Structured command history |
| HUD position | `logs/hud_position.json` | `jarvis_hud.py` | Saved Tkinter window coords |
| Proactive learning | `logs/proactive_learning.json` | `modules/proactive_intelligence.py` | Ignore/accept counts |
| Operational memory | `logs/operational_memory.db` | `operational_memory/store.py` | SQLite events, associations, temporal stats |
| VERONICA memory | `logs/veronica.db` (+ `-wal`/`-shm`) | `veronica/db.py` | SQLite WAL mode; also supports Postgres via `VERONICA_DB_URL` |
| Snapshots | `logs/snapshots.json` | `core/self_healing.py` | Crash-recovery snapshots |

## Related Documentation
- [docs/DATA_FLOW.md](DATA_FLOW.md) — request & shutdown flows
- [docs/MODULES.md](MODULES.md) — detailed module ownership
- [docs/API_CONTRACTS.md](API_CONTRACTS.md) — interface contracts
- [docs/DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md) — coding rules
- [docs/TESTING.md](TESTING.md) — testing and linting
- Existing subsystem notes: [Jarvis.md](Jarvis.md), [EventBus.md](EventBus.md), [CognitiveSystems.md](CognitiveSystems.md), [FRIDAY.md](FRIDAY.md), [Vision.md](Vision.md), [EXAMPLES.md](EXAMPLES.md)
