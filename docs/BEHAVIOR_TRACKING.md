# Behavior & Habit Tracking

JARVIS learns your patterns and provides contextual, personalized responses based on your usage habits.

---

## Overview

The **Behavior Tracker** monitors your daily patterns and adapts JARVIS responses to be more contextual and helpful.

**What it tracks:**
- Daily start/end times
- Music preferences (play counts)
- Browser/app usage frequency
- Command patterns

**What it does:**
- Compares your times to baselines
- Delivers a daily briefing on first launch
- Provides contextual feedback
- Remembers your favorites
- Adapts to your preferences

---

## First Launch of the Day

When you start JARVIS for the first time on a given day, the following sequence runs automatically:

### 1. Start Time Analysis

```bash
[14:12] python jarvis.py

JARVIS: You are 12 minutes late today, Boss. Noted.
```

**Baseline:** `base_start_time` in `memory.json` (default: 14:00)

| Scenario | Message |
|----------|---------|
| >1 hour early | "Boss, you're too early. The system wasn't expecting you yet." |
| 1–60 min early | "You are X minutes early today, Boss. Punctual, almost." |
| Exact | "Right on time, Boss. That's new." |
| 1–60 min late | "You are X minutes late today, Boss. Noted." |
| >1 hour late | "Boss, you're too late. Quite a delayed entrance." |

### 2. Daily Insight

```
JARVIS: For context, Sir — you primarily use Brave,
        you've played 47 songs in total,
        'halka halka' is your most played track.
```

### 3. Daily Briefing

A concise morning briefing with weather, news, and trending topics. See [Daily Briefing](DAILY_BRIEFING.md) for full details.

```
JARVIS: Good to see you, Sir. Here's your daily briefing.
JARVIS: Hot and sunny in Ahmedabad, 38°C...
JARVIS: Here are the latest updates: ...
JARVIS: Trending right now: ...
```

### 4. YouTube Subscription Updates

New videos from subscribed channels announced after the briefing. See [YouTube Subscriptions](YOUTUBE_SUBSCRIPTIONS.md) for setup.

```
JARVIS: Checking your YouTube subscriptions...
JARVIS: You have 2 new videos from your subscriptions.
JARVIS: TechBurner uploaded: iPhone 16 Pro Max Review!
JARVIS: Say 'play it' to watch the first one, Boss.
```

### 5. Pending Task Announcement

After the briefing, JARVIS announces any incomplete tasks for today (including overdue tasks from previous days). See [Task Reminder](TASK_REMINDER.md) for full details.

```
JARVIS: Boss, you have 3 pending tasks today:
  1. [overdue] finish project report
  2. practice maths
  3. solve data analytics questions
```

Silent if there are no pending tasks.

**All five steps run only once per day.** On subsequent launches, `memory.last_active_date` matches today and the entire sequence is skipped.

---

## End of Day

### Logout Phrases

Any of these trigger end-of-day tracking:

```
goodnight jarvis
good night jarvis
logging out for the day
log out for the day
shutting down for the day
goodbye for the day
see you tomorrow
```

### Sleep Time Analysis

```bash
> goodnight jarvis

JARVIS: You are 47 minutes late for sleep, Boss. Don't make a habit of it.
JARVIS: System going offline, good night Boss.
```

**Baseline:** `base_sleep_time` in `memory.json` (default: 00:00)

| Scenario | Message |
|----------|---------|
| Early | "You are X minutes early for sleep, Boss. Unusual." |
| On time | "Right on schedule for sleep, Boss." |
| <30 min late | "You are X minutes late for sleep, Boss." |
| ≥30 min late | "Boss, it is very late. You are X minutes past your sleep time. You should rest now." |

---

## Usage Tracking

### Music Preferences

```bash
> play halka halka
JARVIS: Playing your favourite, 'halka halka'. Good choice, Boss.

> play sawaal
JARVIS: Playing 'sawaal', Boss.
```

**Storage:** `memory.json` → `music_preferences`
```json
{
  "music_preferences": {
    "halka halka": 4,
    "sawaal": 3,
    "moves": 2
  }
}
```

### Browser Preferences

```bash
> open github on chrome
JARVIS: Opening Chrome — your preferred browser, Boss.
```

**Storage:** `memory.json` → `browser_usage`
```json
{
  "browser_usage": {
    "chrome": 7,
    "brave": 3
  }
}
```

### App Usage

Tracks every app opened via `open` commands.

**Storage:** `memory.json` → `app_usage`

### Command Frequency

Tracks every command typed, used by `SuggestionEngine` to suggest likely next actions.

**Storage:** `memory.json` → `command_frequency`

---

## Late Night Check

If you're still active past 00:30 without logging out:

```
JARVIS: Boss, it's past midnight and you're still here. You should sleep.
```

**Trigger:** Active between 00:30 and 06:00 with no `day_end_time` logged.

---

## Configuration

### Baselines

Edit `memory.json`:

```json
{
  "base_start_time": "14:00",
  "base_sleep_time": "00:00"
}
```

**Examples:**
- Morning person: `"base_start_time": "08:00"`
- Night owl: `"base_sleep_time": "02:00"`

### Tolerance Windows

Edit `jarvis.py` → `BehaviorTracker`:

```python
lower_bound = base - 60  # 1 hour early tolerance
upper_bound = base + 60  # 1 hour late tolerance
late_threshold = 30      # 30+ minutes = "very late" for sleep
```

---

## Privacy

All data stored locally in `memory.json`. Never transmitted externally.

**Tracked:** song names, app names, browser names, command text, timestamps  
**Not tracked:** file contents, browsing history, passwords, personal data

---

## API Reference

### BehaviorTracker Methods

```python
# Daily lifecycle
BehaviorTracker.handle_daily_start(memory)   # First-launch sequence
BehaviorTracker.handle_daily_end(memory)     # Logout sequence

# Time analysis
BehaviorTracker.start_time_analysis(memory)
BehaviorTracker.sleep_time_analysis(memory)

# Usage tracking
BehaviorTracker.track_song(memory, song_name)
BehaviorTracker.track_browser(memory, browser_name)
BehaviorTracker.track_app(memory, app_name)
BehaviorTracker.track_command(memory, command)

# Insights
BehaviorTracker.daily_insight(memory)
BehaviorTracker.late_night_check(memory)

# Getters
BehaviorTracker.get_favourite_song(memory) -> Optional[str]
BehaviorTracker.get_preferred_browser(memory) -> Optional[str]

# Contextual responses
BehaviorTracker.music_response(memory, song_name) -> str
BehaviorTracker.browser_response(memory, browser) -> str
```

---

## Troubleshooting

| Problem | Cause | Solution |
|---------|-------|----------|
| Briefing not showing | Already ran today | Runs once per day only |
| Wrong baseline times | Default values | Edit `memory.json` → `base_start_time` |
| Logout not detected | Wrong phrase | Use one of the logout phrases above |
| Favourite song wrong | Low play count | Play counts update automatically |

---

**See also:**
- [Daily Briefing](DAILY_BRIEFING.md) — First-launch briefing details
- [Task Reminder](TASK_REMINDER.md) — Pending task announcement after briefing
- [Suggestion Engine](SUGGESTION_ENGINE.md) — How command_frequency drives suggestions
- [Media Controls](MEDIA_CONTROLS.md) — Commands that get tracked
