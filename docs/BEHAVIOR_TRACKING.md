# Behavior & Habit Tracking

JARVIS learns your patterns and provides contextual, personalized responses based on your usage habits.

---

## Overview

The **Behavior Tracker** monitors your daily patterns and adapts JARVIS responses to be more contextual and helpful. It's like having an assistant that actually knows your habits.

**What it tracks:**
- Daily start/end times
- Music preferences (play counts)
- Browser/app usage frequency
- Command patterns

**What it does:**
- Compares your times to baselines
- Provides contextual feedback
- Remembers your favorites
- Adapts to your preferences

---

## Daily Time Tracking

### Start Time Analysis

**When you first launch JARVIS each day:**

```bash
[14:12] python jarvis.py

JARVIS: You are 12 minutes late today, Boss. Noted.
```

**Baseline:** `base_start_time` in `memory.json` (default: 14:00)

**Feedback types:**
- **Early** (>1 hour before): "Boss, you're too early. The system wasn't expecting you yet."
- **On time** (±1 hour): "You are X minutes early/late today, Boss."
- **Late** (>1 hour after): "Boss, you're too late. Quite a delayed entrance."
- **Exact**: "Right on time, Boss. That's new."

---

### End Time Analysis

**When you log out:**

```bash
> goodnight jarvis

JARVIS: You are 47 minutes late for sleep, Boss. Don't make a habit of it.
```

**Baseline:** `base_sleep_time` in `memory.json` (default: 00:00)

**Feedback types:**
- **Early**: "You are X minutes early for sleep, Boss. Unusual."
- **On time**: "Right on schedule for sleep, Boss."
- **Late** (<30 min): "You are X minutes late for sleep, Boss."
- **Very late** (>30 min): "Boss, it is very late. You are X minutes past your sleep time. You should rest now."

---

### Logout Phrases

**Any of these trigger end-of-day tracking:**
- `goodnight jarvis`
- `good night jarvis`
- `logging out for the day`
- `log out for the day`
- `shutting down for the day`
- `goodbye for the day`
- `see you tomorrow`

---

## Usage Tracking

### Music Preferences

**JARVIS tracks what you play:**

```bash
> play blinding lights
JARVIS: Playing your favourite, 'Blinding Lights'. Good choice, Boss.

> play lofi
JARVIS: Playing 'lofi', Boss.
```

**How it works:**
- Increments play count for each song
- Identifies most-played song
- Provides contextual response for favorites

**Storage:** `memory.json` → `music_preferences`
```json
{
  "music_preferences": {
    "blinding lights": 15,
    "lofi hip hop": 8,
    "jazz": 3
  }
}
```

---

### Browser Preferences

**JARVIS remembers your preferred browser:**

```bash
> open github on chrome
JARVIS: Opening Chrome — your preferred browser, Boss.

> open youtube on brave
JARVIS: Opening Brave, Boss.
```

**How it works:**
- Tracks browser usage frequency
- Identifies most-used browser
- Uses as default for future commands

**Storage:** `memory.json` → `browser_usage`
```json
{
  "browser_usage": {
    "chrome": 45,
    "brave": 12,
    "edge": 3
  }
}
```

---

### App Usage

**JARVIS tracks which apps you open most:**

```bash
> open vscode
JARVIS: Opening VS Code, Boss.
```

**Storage:** `memory.json` → `app_usage`
```json
{
  "app_usage": {
    "vscode": 67,
    "notion": 34,
    "discord": 12
  }
}
```

**Future use:** Could suggest frequently-used apps or create auto-routines.

---

### Command Frequency

**JARVIS tracks which commands you use most:**

**Storage:** `memory.json` → `command_frequency`
```json
{
  "command_frequency": {
    "play": 89,
    "open": 56,
    "close": 23
  }
}
```

**Future use:** Could optimize command parsing or suggest shortcuts.

---

## Daily Insights

**On first launch each day, JARVIS shows insights:**

```bash
[14:00] python jarvis.py

JARVIS: You are 12 minutes late today, Boss. Noted.
        For context, Sir — you primarily use Chrome, 
        you've played 89 songs in total, 
        'Blinding Lights' is your most played track.
```

**Insights include:**
- Preferred browser
- Total songs played
- Most played track

---

## Late Night Check

**If you're still active past midnight:**

```bash
[00:45] > play music

JARVIS: Boss, it's past midnight and you're still here. You should sleep.
```

**Trigger:** Active between 00:30 and 06:00 without logging out

---

## Configuration

### Baselines

Edit `memory.json`:

```json
{
  "base_start_time": "14:00",    // Expected start time (24h format)
  "base_sleep_time": "00:00",    // Expected sleep time (24h format)
  "day_start_time": "",          // Auto-filled on first launch
  "day_end_time": "",            // Auto-filled on logout
  "last_active_date": ""         // Auto-filled (YYYY-MM-DD)
}
```

**Customize for your schedule:**
- Morning person: `"base_start_time": "08:00"`
- Night owl: `"base_sleep_time": "02:00"`
- Flexible: Adjust anytime

---

### Tolerance Windows

Edit `jarvis.py` → `BehaviorTracker`:

```python
# Start time tolerance
lower_bound = base - 60  # 1 hour early
upper_bound = base + 60  # 1 hour late

# Sleep time tolerance
late_threshold = 30  # 30+ minutes = "very late"
```

---

## Privacy

**All data stored locally:**
- File: `memory.json`
- Location: Project root
- Format: JSON
- Never transmitted externally

**What's tracked:**
- ✅ Song names (local)
- ✅ App names (local)
- ✅ Browser names (local)
- ✅ Command types (local)
- ✅ Timestamps (local)

**What's NOT tracked:**
- ❌ File contents
- ❌ Browsing history
- ❌ Personal data
- ❌ Passwords
- ❌ Anything outside JARVIS commands

---

## Use Cases

### 1. Accountability
Track your work hours and sleep schedule:
```
[09:15] Late start → "You are 15 minutes late"
[01:30] Late sleep → "You are 90 minutes past sleep time"
```

### 2. Personalization
Get contextual responses:
```
> play blinding lights
JARVIS: "Playing your favourite..."
```

### 3. Habit Formation
See patterns over time:
```
Daily insights show:
- Consistent late starts
- Preferred tools
- Music patterns
```

### 4. Productivity Insights
Understand your tool usage:
```
Most used apps:
1. VS Code (67 times)
2. Notion (34 times)
3. Discord (12 times)
```

---

## API Reference

### BehaviorTracker Methods

```python
# Daily tracking
BehaviorTracker.handle_daily_start(memory)
BehaviorTracker.handle_daily_end(memory)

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

# Responses
BehaviorTracker.music_response(memory, song_name) -> str
BehaviorTracker.browser_response(memory, browser) -> str
```

---

## Troubleshooting

### Insights not showing?
**Cause:** First launch of the day already happened  
**Solution:** Insights only show on first launch each day

### Wrong baseline times?
**Cause:** Default values don't match your schedule  
**Solution:** Edit `memory.json` → `base_start_time`, `base_sleep_time`

### Logout not detected?
**Cause:** Didn't use logout phrase  
**Solution:** Say one of the logout phrases (e.g., "goodnight jarvis")

### Favorite song wrong?
**Cause:** Play counts not updated  
**Solution:** Play counts update automatically; most-played = favorite

---

## Best Practices

### 1. Set Accurate Baselines
Match your actual schedule:
```json
{
  "base_start_time": "09:00",  // When you usually start
  "base_sleep_time": "23:00"   // When you usually sleep
}
```

### 2. Use Logout Phrases
Always log out properly:
```bash
> goodnight jarvis
```

### 3. Review Insights
Check daily insights to understand patterns.

### 4. Adjust Baselines
Update as your schedule changes:
- New job hours
- Seasonal changes
- Lifestyle adjustments

---

**See also:**
- [Media Controls](MEDIA_CONTROLS.md) — Commands that get tracked
- [Routines](ROUTINES.md) — Automate based on your patterns
- [Scheduling](SCHEDULING.md) — Schedule around your habits
