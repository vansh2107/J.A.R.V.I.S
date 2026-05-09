# Controlled Emotional Intelligence Architecture

J.A.R.V.I.S. now features an emotionally adaptive intelligence layer that allows the assistant to subtly adjust its communication style, tone, and behavior based on your emotional context and situational stress.

---

## 🏗️ Architecture

The system is coordinated by the **EmotionalIntelligence** module (`core/emotional.py`), which monitors interaction patterns without crossing into manipulative behavior.

### 1. Emotional Context Analysis
J.A.R.V.I.S. infers emotional context from non-invasive signals:
- **Frustration Detection**: Monitored via command repetition (e.g., saying the same thing twice), rapid corrections ("Not that one"), and system failure density.
- **Urgency/Rushed State**: Detected through linguistic markers ("quick", "now", "ASAP") and interaction pacing.
- **Focus Depth**: Synthesized from the Ambient Intelligence layer to determine when silence is more valuable than commentary.

### 2. Adaptive Tone & Communication
The **Personality Layer** automatically reacts to emotional state changes:
- **Frustrated State**: Personality shifts to `analytical`. Verbosity becomes `minimal`. Humor is suppressed. The assistant becomes exceptionally direct and calm to reduce friction.
- **Rushed State**: Personality shifts to `urgent`. Responses are limited to 1-5 words maximum. Proactive suggestions are deferred.
- **Relaxed State**: Personality returns to `composed` or `casual`. Subtle dry wit and more detailed explanations are permitted.

---

## 🛡️ Emotional Restraint & Safety

J.A.R.V.I.S. follows a strict "Composed Professional" model:
- **No Fake Empathy**: The assistant does not pretend to feel emotions or offer "speeches" about how it feels.
- **No Manipulation**: The system never uses guilt-trips, simulated suffering, or possessive language ("I was worried about you").
- **No Dependency**: Interactions are optimized for operational efficiency, not emotional attachment.
- **Privacy-First**: Emotional inference is probabilistic and remains local to your device.

---

## 🗣️ Adaptive Behavior Examples

### During Frustration
- **User**: "Open the file. No, the OTHER file. Stupid error."
- **J.A.R.V.I.S. Behavior**: 
    - Mood: `frustrated`. 
    - Tone: `analytical`. 
    - Response: "Understood. Switching to alternative file matching." (Concise, no wit, no apology-spam).

### During Rushed Workflow
- **User**: "Give me the status report ASAP."
- **J.A.R.V.I.S. Behavior**: 
    - Mood: `rushed`. 
    - Response: "Report generated. [Link]" (Minimalist, zero fluff).

### During Relaxed Interaction
- **User**: "That was actually pretty helpful, JARVIS."
- **J.A.R.V.I.S. Behavior**: 
    - Mood: `calm`. 
    - Response: "I strive to be useful, Boss. Shall we move to the next task?" (Polite, slightly more detailed).

---

## 📡 Emotional Events

The system uses the following events on the **Event Bus**:
- `EmotionalStateChanged`: Published when frustration or urgency levels cross a threshold.
- `InteractionToneUpdated`: Published when the personality layer adjusts its internal maps.
- `InterruptionSuppressed`: Logged when the assistant chooses silence due to user stress.

---

**See Also:**
- [Personality Layer](PERSONALITY_LAYER.md) — Tone and humor management
- [Ambient Intelligence](AMBIENT_INTELLIGENCE.md) — Focus and presence awareness
- [Conversational Continuity](CONVERSATIONAL_CONTINUITY.md) — Dialogue persistence
