# Daily Briefing System

JARVIS delivers a concise morning briefing on the **first launch of each day** — weather, latest news, and a trending topic. Subsequent launches the same day skip the briefing entirely.

---

## What You Hear

```
JARVIS: Good to see you, Sir. Here's your daily briefing.

JARVIS: Checking today's weather...
JARVIS: Hot and sunny in Ahmedabad, 38°C. Feels like 41°C.

JARVIS: Fetching latest headlines...
JARVIS: Here are the latest updates:
        India's GDP growth forecast revised upward to 7.2%...
        [up to 500 characters of top news]

JARVIS: Looking up what's trending...
JARVIS: Trending right now:
        IPL 2026 playoffs, Budget 2026, AI regulation bill...

JARVIS: That's your briefing for today, Sir. Ready when you are.

JARVIS: Boss, you have 3 pending tasks today:
  1. work on remonk reminder
  2. practice maths
  3. solve data analytics questions
```

The task announcement runs immediately after the briefing. If there are no pending tasks, JARVIS stays silent.

---

## Trigger Logic

The briefing fires **once per day** on first launch. It is gated by `memory.last_active_date`:

```
Launch JARVIS
    ↓
BehaviorTracker.handle_daily_start(memory)
    ↓
Is memory.last_active_date == today?
    ├─ YES → Skip everything (already ran today)
    └─ NO  → Set last_active_date = today
             Run start-time analysis
             Run daily insight
             Run daily_briefing()  ← fires here
```

Second launch same day → `last_active_date` already matches → briefing never runs again.

---

## Sections

### 1. Weather
- Query: `"weather today Ahmedabad"`
- Source: `SearchManager.answer_with_realtime()` → Serper API + AI summary
- Output capped at **400 characters**
- Fallback: "Weather data unavailable right now, Sir."

### 2. Latest News
- Query: `"latest news India today"`
- Source: `SearchManager.answer_with_realtime()` → Serper/NewsAPI + AI summary
- Output capped at **500 characters**
- Fallback: "No news data available right now, Sir."

### 3. Trending Topic
- Query: `"trending topics India today"`
- Source: `SearchManager.answer_with_realtime()` → Serper + AI summary
- Output capped at **300 characters**
- Fallback: "Trending data unavailable right now, Sir."

---

## Design Rules

| Rule | Detail |
|------|--------|
| Once per day only | Gated by `memory.last_active_date` |
| Terminal + voice only | No browser opened |
| Each section independent | One section failing never kills the others |
| Total runtime | Under ~20 seconds |
| `INSUFFICIENT_DATA` handled | Replaced with clean fallback message |
| Output capped | Prevents runaway long responses |

---

## Failure Handling

Each section is wrapped in its own `try/except`. If Serper API is down, the key is missing, or the AI returns `INSUFFICIENT_DATA`, JARVIS says a short fallback and moves to the next section.

```python
try:
    weather = SearchManager.answer_with_realtime("weather today Ahmedabad")
    if weather and "INSUFFICIENT_DATA" not in weather:
        jarvis_say(weather[:400], Colors.GREEN)
    else:
        jarvis_say("Weather data unavailable right now, Sir.", Colors.YELLOW)
except Exception:
    jarvis_say("Could not fetch weather, Sir.", Colors.YELLOW)
```

---

## Configuration

### Change the City
Edit `daily_briefing()` in `jarvis.py`:
```python
weather = SearchManager.answer_with_realtime("weather today Mumbai")
#                                                              ^^^^^^
```

### Disable the Briefing
Comment out the call in `BehaviorTracker.handle_daily_start()`:
```python
# daily_briefing(memory)
```

### Add a Section
Add another `try/except` block inside `daily_briefing()` following the same pattern.

---

## Required API Keys

The briefing uses `SearchManager` which requires:

| Key | Purpose | `.env` variable |
|-----|---------|-----------------|
| Serper API | Google search results | `SERPER_API_KEY` |
| NewsAPI | News headlines fallback | `NEWS_API_KEY` |
| Groq/xAI | AI summarization | `XAI_API_KEY` |

Without these keys, each section falls back to its error message gracefully.

---

## Relationship to Behavior Tracking

The daily briefing is part of the first-launch sequence managed by `BehaviorTracker.handle_daily_start()`. The full first-launch sequence is:

1. Set `memory.day_start_time` and `memory.last_active_date`
2. `start_time_analysis()` — early/late/on-time feedback
3. `daily_insight()` — preferred browser, total songs, favourite track
4. `daily_briefing()` — weather, news, trending ← this feature
5. `TaskReminder.announce_pending_tasks()` — pending task list ← runs after briefing

---

**See also:**
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — Full first-launch sequence
- [Architecture](ARCHITECTURE.md) — SearchManager and real-time data flow
- [Task Reminder](TASK_REMINDER.md) — Pending task announcement after briefing
