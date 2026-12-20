# J.A.R.V.I.S. Ecosystem Architecture

## Overview
J.A.R.V.I.S. is a distributed, multi-agent cognitive ecosystem. It transcends traditional single-loop chatbots by decoupling perception, cognition, and execution into distinct async-native subsystems. The architecture operates entirely on a pub/sub paradigm via a centralized `EventBus`, allowing subsystems to monitor, react, and automate across desktop and mobile form factors.

## Core Design Philosophy
1. **Asynchronous First:** No subsystem should block the main event loop. AI generation, desktop perception, and mobile sockets run in daemon threads or separate event loops.
2. **Decoupled Intelligence:** Systems like `PresenceManager`, `MemoryManager`, and `AutomationEngine` operate purely by observing Event Bus traffic. They do not hold hard references to each other.
3. **Resilience & Self-Healing:** The `HealthManager` monitors subsystem heartbeats and implements exponential backoff / circuit breakers to restore failed services automatically.

## System Topology

```mermaid
graph TD
    subgraph Cognitive Layer
        JARVIS[J.A.R.V.I.S. Core]
        PRES[Presence Engine]
        MEM[Operational Memory]
        AUTO[Automation Planner]
    end

    subgraph Perception Layer
        VIS[VISION Desktop Node]
        FRI[FRIDAY Mobile App]
    end

    subgraph Operational Layer
        BUS[Universal Event Bus]
        HLT[Health & Recovery]
        HUD[Operational Dashboard]
    end

    VIS -->|Desktop Telemetry| BUS
    FRI -->|Mobile Telemetry| BUS
    
    BUS --> PRES
    BUS --> MEM
    BUS --> HLT
    BUS --> HUD
    
    PRES -->|Presence State| BUS
    MEM -->|Habits & Routines| BUS
    
    BUS --> AUTO
    AUTO -->|Execution Signals| JARVIS
    
    JARVIS -->|Dispatch Commands| FRI
    JARVIS -->|System Actions| VIS
```

## Subsystem Responsibilities
- **Core Orchestrator (`jarvis.py`):** The terminal CLI and central dispatch. Handles natural language understanding, user intents, and executing physical shell/browser actions. A deterministic classifier (`cognition/command_intent.py`) double-checks the AI router so command-shaped requests are never answered as chat.
- **VISION (`/VISION/`):** A daemonized process doing continuous OCR and screen analysis. Acts as the "eyes" of the assistant.
- **FRIDAY (`/FRIDAY/`):** The Android companion app bridge. Connects via WebSockets to synchronize mobile notifications, battery, location, and relay commands.
- **Cognitive Engines (`/presence/`, `/operational_memory/`, `/automation/`):** Together, these construct JARVIS's awareness. They convert raw noise (e.g. `chrome_opened`) into semantic insights (e.g. `User is Coding`).
- **Proactive Intelligence (`/modules/proactive_intelligence.py`):** Attention-aware scheduler that decides *when* to speak and *what* is worth saying: breaks, system risk, anticipation (calendar, mail, tasks, disk, weather), companion chatter, and focus-batched alerts. OAuth-backed sources come from `modules/anticipation.py`.
- **Google Integrations (`/integrations/google/`):** Gmail, Calendar, Contacts, Docs, Drive, Sheets, Tasks and YouTube behind one shared OAuth module, plus a natural-language command layer (`commands.py`) that executes email/calendar/task requests without fixed prefixes. Credentials and per-API tokens live under `secrets/` (gitignored).
- **Voice Input (`modules/voice_input.py`):** One shared speech-to-text engine behind the HUD mic button and the dashboard VOICE button. Both toggle a continuous listening session; recognised phrases enter the same `handle_command` pipeline as typed input.
- **Operational Layer (`/health/`, `/dashboard/`):** Monitors the health of all subsystems and exposes a live Web UI. `/dashboard/` is the operational HUD; `/dashboard/chat` is the conversation console (dialogue only, with speech and a VOICE toggle at `/dashboard/voice/toggle`), fed by `core/conversation_bus.py`.

## Execution Lifecycle
1. **Boot (`startup_orchestrator.py`):** Loads subsystems in strict stages. Starts background threads, mounts FastAPI routers for FRIDAY and HUD, and initializes the Event Bus.
2. **Telemetry Ingest:** VISION and FRIDAY stream JSON to the Event Bus continuously.
3. **Cognitive Distillation:** The Presence Engine resolves current state. Operational Memory logs it.
4. **Proactive Planning:** If the Automation Planner detects a condition match (e.g., `presence == "meeting_mode"`), it compiles an Execution Plan and fires commands.
5. **Execution:** The `ActionExecutor` parses commands and modifies the host OS or sends WebSocket payloads to the phone.
