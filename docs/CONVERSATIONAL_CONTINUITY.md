# Conversational Continuity System

J.A.R.V.I.S. now supports persistent multi-turn conversational understanding, context carry-forward, and interruption handling.

---

## 🏗️ Architecture

The system consists of several modular dialogue intelligence layers:

### 1. Dialogue State Manager (`core/dialogue_state.py`)
Maintains the real-time state of the conversation, including:
- **Message History**: Last 10 turns of interaction.
- **Resolved Entities**: Memory of last referenced apps, files, contacts, and workflows.
- **Task Stack**: A LIFO stack for managing ongoing and interrupted tasks.

### 2. Intent Continuity & Reference Resolution
The **ReasoningAgent** and **IntentRouter** now use dialogue history and system context to resolve ambiguous references:
- *"Close this"* → Resolves to the currently active app.
- *"Pause"* → Resolves to the active media source.
- *"Reply to him"* → Resolves to the last discussed or visible contact.

### 3. Interruption Recovery
The **Orchestrator** manages task suspensions. If a user interrupts an ongoing workflow (e.g., "Wait, pause music first"), J.A.R.V.I.S:
1. Temporarily suspends the current task.
2. Executes the interruption.
3. Automatically resumes the original task flow.

---

## 💬 Dialogue Examples

### Intent Correction
> **User**: Open Spotify.  
> **User**: No wait, YouTube.  
> **JARVIS**: Cancelling Spotify request... Opening YouTube, Boss.

### Reference Resolution
> **User**: Search for 'Inception' on YouTube.  
> **JARVIS**: Showing results for 'Inception'...  
> **User**: Play it.  
> **JARVIS**: Playing 'Inception' on YouTube, Boss.

### Task Stacking (Interruption)
> **User**: Compose an email to John.  
> **JARVIS**: Sure, what's the subject?  
> **User**: Wait, what's the weather like?  
> **JARVIS**: It's 25°C and sunny. Resuming your email to John... What's the subject?

---

## 🤖 Multi-Agent Integration

- **ReasoningAgent**: Primary dialogue logic and intent refinement.
- **Orchestrator**: Task stack management and interruption handling.
- **MemoryAgent**: Long-term carry-forward of conversational habits.
- **ContextAgent**: Provides real-time system context (active app, media, etc.) for reference resolution.

---

## 📡 Event Bus Integration

The system publishes the following events:
- `IntentStarted`: Triggered when a new intent is recognized.
- `TaskInterrupted`: Triggered when a task is paused by a new command.
- `TaskResumed`: Triggered when a previous task is restored.
- `DialogueContextUpdated`: Triggered when history or entities change.

---

**See also:**
- [Architecture](ARCHITECTURE.md) — System design overview
- [Reasoning Agent](IMPLEMENTATION.md) — Multi-step reasoning details
- [Context Engine](CONTEXT_ENGINE.md) — Real-time world model
