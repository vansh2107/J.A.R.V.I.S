# Persistent Memory — Long-Term Session & Habit Memory

Long-term memory system that persists across restarts. JARVIS remembers your workflows, habits, projects, and sessions — and uses that knowledge to restore context and make proactive suggestions.

---

## What It Remembers

- Which apps you opened and in what combinations
- What workflow you were in when JARVIS last shut down
- Which apps you open together (co-occurrence habits)
- What you typically do at different times of day
- Named projects detected from active window titles
- Your preferred browser (from actual usage, not config)

---

## Commands It Powers

| You say | JARVIS does |
|---|---|
| `continue where I left off` | Restores last session workflow |
| `resume yesterday's work` | Opens app from last saved snapshot |
| `open my coding setup` | Opens VS Code (if coding was last workflow) |
| `open what I was working on` | Resolves from session snapshot |
| `resume session` | Restores last active workflow |

---

## Proactive Suggestions

On startup, if a recent session exists (< 20 hours old), JARVIS suggests resuming:

```
JARVIS: You were coding (context_engine.py - J.A.R.V.I.S) about 8 hours ago. Resume?
```

When you open an app, JARVIS hints at companion apps based on your habits:

```
> open kiro
JARVIS: You usually open jarvis.docx alongside kiro, Boss.
```

Both use cooldowns — no repeated interruptions.

---

## Habit Analysis

Mined automatically from `logs.json` — no extra tracking needed.

### App Co-occurrence
Apps opened within 30 minutes of each other are tracked as co-occurring pairs.

Example from real usage:
```
kiro     → jarvis.docx, chatgpt, instagram.com
brave    → remonkreminder.com
```

### Time-of-Day Patterns
Detects what you typically do at each time of day:

| Time | Typical activity |
|---|---|
| Morning (6–12) | general |
| Afternoon (12–18) | coding |
| Evening (18–22) | general |
| Night (22–6) | general |

### Preferred Browser
Detected from actual log history — not from config.

---

## Session Snapshots

A snapshot is saved automatically:
- When your workflow changes (via event bus)
- When you say `goodnight jarvis`
- When you type `exit` or `quit`

Each snapshot records:
```json
{
  "timestamp": "2026-05-09T22:45:00",
  "workflow": "coding",
  "active_apps": ["kiro"],
  "media_title": "Mushk - Ali Zafar",
  "browser_tab": "context_engine.py - J.A.R.V.I.S - Kiro",
  "label": "context_engine.py - J.A.R.V.I.S - Kiro",
  "confidence": "0.35"
}
```

Last 30 snapshots are kept. Stored in `sessions.json`.

---

## Project Memory

JARVIS auto-detects project names from active window titles and saves them.

Pattern matching:
- `context_engine.py - J.A.R.V.I.S - Kiro` → project: `J.A.R.V.I.S`
- `jarvis.docx - Word` → project: `jarvis.docx`

Projects are stored in `sessions.json` under `projects` key with usage count and last-updated timestamp.

---

## Storage

| File | Contents |
|---|---|
| `sessions.json` | Session snapshots + named projects |
| `logs.json` | Action history (read-only by habit analyzer) |
| `memory.json` | Existing app/command/music usage (unchanged) |

`sessions.json` is written atomically (write to `.tmp`, then rename) to prevent corruption.

---

## 🤖 Multi-Agent Integration

The Persistent Memory system is now managed by the **MemoryAgent**.

- **MemoryAgent**: Handles long-term persistence, habit analysis, and session snapshots.
- **ContextAgent**: Provides the real-time snapshots that MemoryAgent persists.
- **ReasoningAgent**: Queries MemoryAgent to personalize responses and plans.

---

## Storage & Implementation

- **Logic**: `persistent_memory.py` and `agents/memory_agent.py`
- **Data**: 
    - `sessions.json`: Snapshots and projects.
    - `memory.json`: Traditional frequency-based memory.
    - `logs.json`: Raw activity logs for habit mining.

---

## Configuration

Memory settings are managed in `.env` and the `MemoryAgent` class.

---

**See also:**
- [Context Engine](CONTEXT_ENGINE.md) — real-time world model and vague command resolution
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — daily start/end time, sleep analysis
- [Routines](ROUTINES.md) — named multi-step command sequences

