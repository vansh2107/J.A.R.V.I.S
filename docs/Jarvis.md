# J.A.R.V.I.S. Core Orchestrator

## Overview
`jarvis.py` acts as the master dispatch and CLI interface for the ecosystem. While the surrounding modules handle autonomous monitoring, the Core provides direct interaction, intent routing, and AI fallback resolution.

## The Hybrid Execution Pipeline
When a user issues a command (via text or voice), JARVIS processes it through a strict pipeline to prevent AI hallucinations on deterministic tasks.

```mermaid
sequenceDiagram
    participant User
    participant CLI
    participant Router
    participant Executor
    participant AI
    
    User->>CLI: Input Command
    CLI->>Router: Parse Intent
    
    alt is Manual/Deterministic Command?
        Router->>Executor: Execute Directly (e.g., "mute volume")
        Executor-->>CLI: Success
    else is Automation Routine?
        Router->>Executor: Execute Routine Macros
        Executor-->>CLI: Success
    else is Real-time Query?
        Router->>Executor: Fetch Web Search/Weather
        Executor-->>CLI: Speak Result
    else 
        Router->>AI: Generate LLM Response
        alt AI says chat but input is command-shaped?
            AI-->>Router: fallback/classifier rescue
            Router->>Executor: Reclassified & executed
            Executor-->>CLI: Success
        else genuine conversation
            AI-->>CLI: Conversational Reply
        end
    end
```

## Natural-Language Command Rescue
`cognition/command_intent.py` is a conservative, offline second opinion on the
AI router. When the model answers with `chat`/`fallback` for an unambiguously
imperative request ("pause", "lock my computer", "read my emails"), the
classifier re-routes it to the execution layer, so a degraded or rate-limited
model can never turn a command into conversation. It also guards the search
intercept, so "find my file report.pdf" is not hijacked into a web search.
Only imperative phrasing is claimed; questions and greetings stay conversation.

## Natural-Language Google Actions
`integrations/google/commands.py` handles free-form email, calendar and task
requests before the AI router runs: reading mail, drafting and sending (always
with one explicit confirmation), scheduling meetings, and adding tasks. When
phrases like "tomorrow at 3" need parsing, `utilities/nl_datetime.py` resolves
them without external dependencies.

## Boot Sequence (`startup_orchestrator.py`)
JARVIS requires absolute determinism during boot to prevent race conditions. The Orchestrator initiates 13 strict phases:

1. **Guard Locks:** Prevents spurious speech outputs.
2. **System Checks:** Verifies OS compatibility.
3. **Persistent Memory:** Loads user preferences and past context.
4. **Subsystem Invocation:** Boots `VISION` and `FRIDAY` websockets.
5. **Background Agents:** Loads `WhatsApp Intelligence` and `YouTube Watcher`.
6. **Cognitive Loop Boot:** Initializes `PresenceManager`, `MemoryManager`, and `AutomationManager`.
7. **Health/Ops:** Boots the `HealthManager` and `DashboardManager` on port 8080.
   The dashboard serves the operational HUD at `/dashboard/` and the
   conversation console at `/dashboard/chat` (dialogue only, with speech and a
   VOICE toggle driven by `/dashboard/voice/toggle`).
8. **Briefing Compilation:** Evaluates overnight tasks, emails, calendar events,
   today's Google Calendar agenda, and the unread-mail count.
9. **Release Guard:** Unlocks TTS and delivers the morning briefing.

## Action Context
The `ActionExecutor` relies on `ActionContext`, a highly volatile short-term memory store allowing conversational command chaining. 
- *User:* "What's the weather in Tokyo?" -> JARVIS responds.
- *User:* "What time is it there?" -> JARVIS resolves "there" using `ActionContext`.

## Terminal vs. Dashboard
The terminal is reserved for **logs** (subsystem output, errors, VERONICA,
automation traces). The **conversation** lives on the web dashboard at
`/dashboard/chat`. `jarvis_say()` is the single chokepoint: it publishes every
reply to `core/conversation_bus.py`, which the dashboard streams over a
WebSocket, and speaks it via TTS. Set `JARVIS_TERMINAL_ECHO=1` to also print
the conversation to the terminal. The bus carries the user's inputs, JARVIS's
replies, a "typing" indicator and an online/offline status — never the logs.

## Voice Input
`modules/voice_input.py` is the single voice engine behind every capture path:
- **HUD mic button** and the **dashboard VOICE button** (`POST /dashboard/voice/toggle`)
  both toggle one continuous listening session (`start_continuous()` /
  `stop_continuous()`): speak freely, each phrase executes like a typed command.
- The loop pauses while JARVIS is speaking (active TTS process or queued text)
  so the microphone never hears JARVIS's own replies.
- The terminal keeps the one-shot flow: type `voice` or press `Ctrl+L` for a
  single utterance with manual confirmation.
