# Multi-Agent Architecture

JARVIS has evolved from a monolithic assistant into a modular, distributed intelligence system. This architecture ensures scalability, parallel processing, and clear separation of concerns.

---

## 🏗️ The Core

The system is built around central components located in the `core/` directory:

1. **[Event Bus](core/event_bus.py)**: A thread-safe publisher/subscriber system.
2. **[Agent Base](core/agent.py)**: Lifecycle management for all agents.
3. **[Orchestrator](core/orchestrator.py)**: The central coordinator for task routing and agent management.
4. **[Dialogue State](core/dialogue_state.py)**: Maintains conversational history, entity memory, and a task stack for interruptions.
5. **[Personality Layer](core/personality.py)**: Controls tone, mood, verbosity, and behavioral consistency.
6. **[Startup Orchestrator](core/startup_orchestrator.py)**: 13-phase sequential boot pipeline that eliminates race conditions.
7. **[Startup Guard](core/startup_guard.py)**: Patches `jarvis_say()` during boot to defer non-critical output until the system is ready.

---

## 🚀 Startup Orchestration Pipeline

`core/startup_orchestrator.py` manages a strict 13-phase sequential boot sequence. Each phase must complete before the next begins, eliminating race conditions that would otherwise occur when agents and background services initialize concurrently.

### Boot Phases

| # | Phase | Description |
|---|-------|-------------|
| 1 | Core Init | Initialize event bus, agent registry, and base infrastructure |
| 2 | Voice Ready | Bring up the Voice Agent and TTS queue |
| 3 | Context Init | Start the Context Engine world model (silent) |
| 4 | Memory Restore | Load persistent memory and restore last session (silent) |
| 5 | Boot Greeting | Deliver the cinematic startup greeting |
| 6 | Startup Animation | HUD boot animation and visual pause |
| 7 | Daily Briefing | Weather, news, trending topics (first launch of day only) |
| 8 | Pending Tasks | Announce any pending or overdue tasks |
| 9 | Proactive Suggestions | Surface habit-based suggestions from the previous session |
| 10 | Background Activation | Start background monitors (YouTube watcher, app cache) |
| 11 | Notification Activation | Unlock the Notification Agent (WhatsApp, system alerts) |
| 12 | Ambient Activation | Unlock Ambient Intelligence and Proactive agents |
| 13 | Idle Listening | Enter the main input loop — system fully ready |

### Events Published

- `SystemBootStarted` — emitted at phase 1
- `GreetingCompleted` — emitted after phase 5
- `BriefingCompleted` — emitted after phase 7
- `StartupSequenceCompleted` — emitted after phase 13

---

## 🤖 The Agents (`agents/`)

JARVIS employs 11 specialized agents, each running its own internal logic:

| Agent | Responsibility | Key Features |
|-------|----------------|--------------|
| **Reasoning** | Planning & Intent | Intent detection, planning, multi-step reasoning |
| **Action** | Execution | System commands, app management, file automation |
| **Voice** | Speech Output | Sequential TTS queue, PowerShell/SAPI wrapper |
| **Vision** | Visual Perception | Screen capture, OCR, screen analysis |
| **Context** | Awareness | Battery, idle tracking, workflow inference |
| **Memory** | Persistence | Session snapshots, preference recall, habit storage |
| **Search** | Research | Web search, NewsAPI integration, AI grounding |
| **Notification** | Monitoring | Windows notification listener (WhatsApp, System) |
| **Proactive** | Anticipation | Habit-based suggestions, companion app prompts |
| **Workflow** | Sequences | Routine execution, multi-step session restoration |
| **Security** | Safety | Access control and safety enforcement |
| **Testing** | Quality Assurance | Central testing infrastructure (sub-engines in development) |

---

## 📦 Modular Logic (`modules/`)

To keep agents lightweight, core logic is extracted into independent modules:

- `ai.py`: Intent routing and chat generation.
- `executor.py`: Low-level system command execution.
- `whatsapp.py`: WhatsApp messaging and automation.
- `whatsapp_listener.py`: Background WhatsApp notification listener.
- `search.py`: Google Serper and NewsAPI wrappers.
- `system.py`: System health and file operations.
- `media.py`: Windows Media Transport controls.
- `behavior.py`: Habit tracking and prediction.
- `routine.py`: Routine storage and management.
- `parser.py`: Command parsing and regex matching.
- `context_engine.py`: Real-time world model and workflow inference.
- `persistent_memory.py`: Long-term memory persistence and session management.
- `proactive_intelligence.py`: Attention-aware proactive alert logic.
- `RSSextractor.py`: YouTube RSS feed channel ID extraction tool.
- `colors.py`: Terminal color constants and formatting utilities.
- `main.py`: Multi-agent-only entry point (not the primary production entry point).

---

## 🔄 Execution Flow

1. **Boot**: `jarvis.py` invokes the Startup Orchestrator, which runs all 13 boot phases in sequence.
2. **Input**: User types/speaks a command.
3. **Dispatch**: Raw text is sent to the **Orchestrator**.
4. **Context**: Orchestrator gathers system context (active app, media) and dialogue state.
5. **Reasoning**: **Reasoning Agent** analyzes intent using both system and dialogue context (resolving references like "this", "that").
6. **Task Management**: Intent is pushed to the **Dialogue Stack**. If a previous task is active, it is paused.
7. **Planning**: Reasoning Agent returns actions.
8. **Execution**: Orchestrator dispatches sub-tasks to relevant agents (Action, Vision, Search).
9. **Resumption**: Once completed, the task is popped from the stack, and any paused task is resumed.
10. **Feedback**: **Voice Agent** speaks the result; **Dialogue State** is updated with the response.

---

## ✅ Advantages

- **Race-Condition Free**: The 13-phase startup orchestrator ensures every subsystem is ready before the next depends on it.
- **Non-Blocking**: Heavy tasks (like web searching or notification monitoring) run in background threads/agents without freezing the UI.
- **Extensible**: Adding a new skill is as simple as creating a new agent in `agents/`.
- **Robust**: If one agent fails, the orchestrator and other agents continue to function.
- **Clean**: Logic is isolated into focused modules and agents — no monolithic files.
