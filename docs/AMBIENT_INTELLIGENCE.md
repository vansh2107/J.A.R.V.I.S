# Ambient Intelligence Architecture

J.A.R.V.I.S. now features an Ambient Intelligence layer that allows the assistant to remain continuously environment-aware, presence-aware, and behavior-adaptive without requiring constant explicit commands.

---

## 🏗️ Architecture

The system is coordinated by the **AmbientManager** (`core/ambient.py`), which synthesizes low-level context signals into high-level ambient states.

### 1. Presence & Focus Awareness
J.A.R.V.I.S. continuously monitors your presence and focus levels:
- **Presence**: Detects `active`, `idle`, and `returned` states based on system input and activity bursts.
- **Focus Mode**: Infers focus depth:
    - **Deep Work**: (Coding/Designing) Minimizes interruptions, reduces verbosity.
    - **Focused**: (Meetings/Gaming) Suppresses non-critical notifications.
    - **Casual**: (Browsing/Messaging) Allows detailed and witty interactions.

### 2. Interruption Sensitivity
The **InterruptionController** determines when J.A.R.V.I.S. is allowed to speak or notify based on the current ambient state and the urgency of the information:
- **Silent Mode**: (During Meetings) Only critical life-safety or security alerts are permitted.
- **Low Sensitivity**: (During Deep Work) Suggestions and low-priority reminders are deferred.
- **High Sensitivity**: (Casual Usage) All notifications and proactive suggestions are delivered normally.

---

## 📡 Ambient Adaptation

### Adaptive Personality
The **Personality Layer** automatically listens for `AmbientStateChanged` events and adjusts:
- **Tone**: Becomes more analytical and direct during deep focus.
- **Verbosity**: Shifts to minimal/operational responses during work sessions.
- **Presence Mode**: Automatically toggles between `available` and `silent`.

### Smart Notification Management
The **Notification Agent** and **Proactive Agent** respect the ambient interruptibility policy:
- **Suppression**: WhatsApp or system notifications are logged silently during focus.
- **Deferral**: Proactive recommendations (like "Open Spotify") are held back until you transition out of a high-focus workflow.

---

## 💬 Ambient Behavior Examples

### User Returns to Desk
- **Signal**: `UserActive` event after 10+ minutes of idle.
- **Behavior**: J.A.R.V.I.S. publishes `UserReturned`, triggers a subtle greeting, and summarizes missed notifications if appropriate.

### Deep Coding Session
- **Signal**: `WorkflowChanged` to `coding` + high typing intensity.
- **Behavior**: Ambient state shifts to `deep_work`. Personality becomes `analytical`. Notifications are deferred.

### Scheduled Meeting
- **Signal**: `MeetingDetected` (via window title or routine).
- **Behavior**: System enters `silent` mode. Only critical system alerts (e.g., low battery) are permitted to interrupt.

---

## ✅ Benefits

- **Non-Intrusive**: J.A.R.V.I.S. stays in the background until truly needed.
- **Subtle Awareness**: The assistant feels "present" without being distracting.
- **Contextual Reliability**: Automation and speech occur only when appropriate for the current environment.

---

**See Also:**
- [Context Engine](CONTEXT_ENGINE.md) — Underlying state monitoring
- [Personality Layer](PERSONALITY_LAYER.md) — Adaptive behavior
- [Proactive Intelligence](PROACTIVE_INTELLIGENCE.md) — Anticipatory suggestions
