# Proactive Intelligence — Attention-Aware Assistance

Background system that observes your environment, infers your state, and assists at the right moment — without becoming intrusive or repetitive.

---

## Core Principle

JARVIS should assist intelligently, not constantly. The system tracks your attention state and only interrupts when the timing and priority are appropriate.

```
Gaming or in a meeting?  → Only critical alerts (battery dying, etc.)
Deep focused work?       → Only high-priority alerts
Normal working?          → All relevant alerts
Idle or relaxed?         → All alerts including low-priority hints
```

---

## Attention States

| State | When | Interruption threshold |
|---|---|---|
| `focused` | Deep coding/designing/writing, low idle | Critical only |
| `working` | Any productive workflow | High+ |
| `gaming` | Game detected (Valorant, Steam, etc.) | Critical only |
| `meeting` | Zoom, Teams, Meet, Discord call | Critical only |
| `relaxed` | Social media, watching, browsing | All |
| `idle` | No input for 2+ minutes | All |

---

## Proactive Scenarios

### Break Reminders
Fires after sustained focus in any workflow — not just coding.

| Workflow | Break reminder after |
|---|---|
| Studying | 60 minutes |
| Designing | 90 minutes |
| Writing | 90 minutes |
| Data work | 90 minutes |
| Coding | 120 minutes (context_engine handles 180min separately) |

Example:
```
JARVIS: You've been designing for 92 minutes, Boss. Consider a short break.
```

### Music Suggestion
If you habitually play music during a workflow (detected from logs), JARVIS suggests it when media isn't playing.

```
JARVIS: You usually play music while coding, Boss. Want me to start something?
```

Only fires if habit is confirmed from co-occurrence data. Cooldown: 2 hours.

### System Resource Warnings
Fires when system is under heavy load.

| Condition | Message |
|---|---|
| CPU ≥ 90% | "CPU is at 94%, Boss. System is under heavy load." |
| RAM ≥ 90% | "RAM usage is at 91%, Boss. Consider closing some apps." |

Battery warnings are handled by the Context Engine (not duplicated here).

### Late-Night Check
Fires after midnight if you're still active.

```
JARVIS: It's past midnight and you're still active, Boss. You should rest.
```

Cooldown: 1 hour. Suppressed if you're idle.

### Time-Based Workflow Prediction
When you return from idle, JARVIS may suggest your typical workflow for that time of day.

```
JARVIS: Based on your habits, you usually code around this time, Boss.
```

Only fires if habit is confirmed from logs. Cooldown: 24 hours.

### Companion App Hints
When you open an app, JARVIS hints at apps you typically open alongside it.

```
> open kiro
JARVIS: You usually open jarvis.docx alongside kiro, Boss.
```

Cooldown: 30 minutes per app. Suppressed if you've ignored it 3+ times.

---

## Ignore Learning

JARVIS tracks which suggestions you act on vs ignore.

- If you issue a related command within 2 minutes of a suggestion → **accepted**
- If 2 minutes pass with no related command → **ignored**

After 3 ignores of the same suggestion type, the cooldown doubles. After 8x the base cooldown, the suggestion is effectively suppressed.

This means JARVIS naturally stops suggesting things you don't care about.

---

## Priority Levels

| Level | Value | Examples |
|---|---|---|
| CRITICAL | 0 | Battery critically low, system overheating |
| HIGH | 1 | CPU/RAM warnings, important reminders |
| MEDIUM | 2 | Break reminders, late-night check |
| LOW | 3 | Music hints, companion apps, time predictions |
| SILENT | 4 | Suppressed entirely |

---

## What It Does NOT Do

- Does not duplicate battery alerts (Context Engine handles those)
- Does not duplicate coding streak at 180min (Context Engine handles that)
- Does not duplicate distraction detection (Context Engine handles that)
- Does not duplicate post-command suggestions (SuggestionEngine handles those)
- Does not duplicate resume suggestions on startup (PersistentMemory handles that)
- Does not interrupt during gaming or meetings (attention gating)
- Does not repeat the same suggestion within its cooldown window
- Does not push suggestions you've repeatedly ignored

---

## 🤖 Multi-Agent Integration

The Proactive Intelligence system is now managed by the **ProactiveAgent**.

- **ProactiveAgent**: Acts as a background supervisor, gating notifications and suggesting actions.
- **ContextAgent**: Provides the attention state (gaming, meeting, etc.) to ProactiveAgent.
- **NotificationAgent**: Channels all alerts through ProactiveAgent for priority gating.
- **MemoryAgent**: Supplies habit data for music and companion predictions.

---

## Storage & Implementation

- **Logic**: `proactive_intelligence.py` and `agents/proactive_agent.py`
- **Agent**: `agents/proactive_agent.py`

---

## Configuration

Proactive behavior is governed by the `ProactiveAgent`. Cooldowns and priority levels can be adjusted in `proactive_intelligence.py`.

---

**See also:**
- [Context Engine](CONTEXT_ENGINE.md) — real-time world model, existing battery/idle/streak alerts
- [Persistent Memory](PERSISTENT_MEMORY.md) — habit data used for music and companion predictions
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — daily start/end time, sleep analysis
- [Suggestion Engine](SUGGESTION_ENGINE.md) — post-command suggestions (separate system)

