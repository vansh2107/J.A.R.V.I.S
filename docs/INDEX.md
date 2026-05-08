# JARVIS Documentation Index

Complete guide to all JARVIS features and technical documentation.

---

## User Guides

### Core Features

#### [Media & App Controls](MEDIA_CONTROLS.md)
Play music, open/close apps, control playback.
- Natural language commands
- Smart tab reuse, auto-minimize
- 55+ pre-mapped web apps
- Intent-aware close (tab vs app vs process)

#### [File & Folder Opening](FILE_OPENER.md)
Open any file or folder on your PC.
- Fuzzy filename matching
- Extension hints, recency priority
- Folder and drive opening

#### [Query Automation](QUERY_AUTOMATION.md)
Automatic platform opening for information queries.
- 4 intent types × 10 domains
- Domain-specific sources (CREX for sports, WebMD for medical, etc.)
- Max 2 platforms, 0 for factual answers

#### [Routines](ROUTINES.md)
Automate command sequences.
- Interactive creation, fuzzy step editing
- Recursive call protection

#### [Scheduling](SCHEDULING.md)
Schedule commands to run automatically.
- Flexible natural language (any word order)
- Windows Task Scheduler — JARVIS doesn't need to stay running

#### [Behavior Tracking](BEHAVIOR_TRACKING.md)
Learn patterns and provide contextual responses.
- Daily start/end time analysis
- Music, browser, app, command tracking
- First-launch sequence

#### [Daily Briefing](DAILY_BRIEFING.md)
Automatic morning briefing on first launch of the day.
- Weather summary
- Latest news headlines
- Trending topic
- YouTube subscription updates
- Runs once per day, terminal + voice only

#### [Task Reminder](TASK_REMINDER.md)
Persistent daily task reminder system.
- Set tasks for today, tomorrow, or any date (DD-MM-YYYY)
- Announced automatically after the daily briefing
- Incomplete tasks roll over to the next day automatically
- Conversational completion: "task 1 is done" → confirmation → deleted

#### [YouTube Subscriptions](YOUTUBE_SUBSCRIPTIONS.md)
New video alerts from subscribed YouTube channels — startup + background polling.
- RSS feeds via `feedparser` — no API key, no quota
- `RSSextractor.py` tool to get channel IDs from any YouTube URL
- Announces up to 3 unseen videos per cycle
- Say `play it` to open the first one

#### [Translation](TRANSLATION.md)
Translate text between 60+ languages.
- Auto-detect source language
- Default target: English
- No API key required

#### [Data Analysis](DATA_ANALYSIS.md)
Analyze CSV and Excel files.
- Statistical insights (avg, max, min per column)
- Trend chart (PNG, auto-opened)
- Linear regression prediction

#### [FRIDAY / Vision](VISION.md)
Screen automation agent — control your PC by describing what to do.
- Activated by prefixing any command with `friday`
- Continuous 1-second screen monitor with live cursor tracking
- Two-pass DPI-aware clicking with dense coordinate grid
- Supports 20 actions: click, type, open app/URL, close, scroll, and more
- Uses shared JarvisHUD and JARVIS voice — no second overlay

#### [Reply System](REPLY_SYSTEM.md)
Send WhatsApp messages and receive intelligent reply suggestions.
- Manual send via natural language command
- Background message detection (polls every 10s)
- AI-generated reply suggestions via Groq
- Confirmation required before any send — never auto-sends

#### [Suggestion Engine](SUGGESTION_ENGINE.md)
Smart post-execution suggestions based on behavior.
- 1 suggestion after every command
- App chaining, music preference, top command, time-based
- Never repeats the same suggestion twice in a row

---

## Technical Documentation

#### [Architecture](ARCHITECTURE.md)
Complete system architecture, data flows, and component map.

#### [Implementation](IMPLEMENTATION.md)
Technical implementation details for all systems.

#### [Command Priority](COMMAND_PRIORITY.md)
Priority system for command routing and execution.

#### [Voice & Rate Limiting](VOICE_AND_RATE_LIMITING.md)
Voice output/input, mute/unmute, rate limiting, adaptive learning.

#### [Screenshot](SCREENSHOT.md)
Capture the full screen on command — HUD excluded, timestamp filename, auto-saved.

---

## Examples & Tutorials

#### [Real-World Examples](EXAMPLES.md)
Practical usage scenarios for every feature.

---

## Quick Reference

### By Use Case

**Play music**
→ [Media Controls](MEDIA_CONTROLS.md)
```
> play halka halka
> play lofi on brave
> pause / next / previous
```

**Open apps or websites**
→ [Media Controls](MEDIA_CONTROLS.md)
```
> open kiro
> open instagram
> open github.com/user/repo
```

**Open files or folders**
→ [File Opener](FILE_OPENER.md)
```
> open jarvis.py
> open downloads
> open d drive
```

**Search for information**
→ [Query Automation](QUERY_AUTOMATION.md)
```
> ipl score today
> petrol pumps near gota
> what is black hole
```

**Translate text**
→ [Translation](TRANSLATION.md)
```
> translate hello to hindi
> translate hola
> translate नमस्ते to french
```

**Analyze a data file**
→ [Data Analysis](DATA_ANALYSIS.md)
```
> analyze sales.csv
> analyze report.xlsx
```

**Use FRIDAY to automate screen tasks**
→ [FRIDAY / Vision](VISION.md)
```
> friday open word and type hello world
> friday what's on screen
> friday close the spotify tab
> friday open youtube and search lofi
```

**Send a WhatsApp message**
→ [Reply System](REPLY_SYSTEM.md)
```
> reply to adish on whatsapp that hello
> reply to mishwa that hi
```

**Respond to an incoming WhatsApp message**
→ [Reply System](REPLY_SYSTEM.md)
```
[JARVIS detects message automatically]
JARVIS: Adish sent you a message.
JARVIS: Suggested reply: "bhai aa ja 😂" — say 'send it' to confirm.
> send it
```

**Automate repetitive tasks**
→ [Routines](ROUTINES.md)
```
> set routine work mode
> activate work mode
```

**Schedule commands**
→ [Scheduling](SCHEDULING.md)
```
> schedule play lofi everyday at 21:00
> schedule activate work mode weekdays at 9:00
```

**Set and track daily tasks**
→ [Task Reminder](TASK_REMINDER.md)
```
> set tasks for tomorrow
> show tasks
> task 1 is done
```

**Control voice output**
→ [Voice & Rate Limiting](VOICE_AND_RATE_LIMITING.md)
```
> mute
> unmute
> voice  (speak a command)
```

---

## Feature Matrix

| Feature | Command | AI Needed | API Key |
|---------|---------|-----------|---------|
| Play music | `play <song>` | No | No |
| Open app | `open <app>` | No | No |
| Close app/tab | `close <app>` | No | No |
| Media controls | `pause / next / previous` | No | No |
| Volume | `increase/decrease volume` | No | No |
| File open | `open <filename>` | No | No |
| WhatsApp send | `reply to <name> that <msg>` | No | No |
| WhatsApp intelligence | Auto (background) + `send it` | Yes | Yes |
| Translation | `translate <text> to <lang>` | Yes | Yes |
| Data analysis | `analyze <file.csv>` | Yes | Yes |
| Info query | `ipl score today` | Yes | Yes |
| Daily briefing | Auto on first launch | Yes | Yes |
| Task reminder | Auto after briefing + `set tasks for` | No | No |
| YouTube subscriptions | Auto on startup + every 30 min | No | **No** |
| Screenshot | `take screenshot` / `capture screen` | No | No |
| **FRIDAY / Vision** | `friday <task>` | **Yes** | **Yes (Groq)** |
| Routines | `set/activate routine` | No | No |
| Scheduling | `schedule <cmd> <day> <time>` | No | No |
| Suggestions | Auto after every command | No | No |

---

## Learning Paths

### New Users
1. [README](../README.md) — Overview and setup
2. [Media Controls](MEDIA_CONTROLS.md) — Basic commands
3. [File Opener](FILE_OPENER.md) — Opening files
4. [Routines](ROUTINES.md) — Create first routine
5. [Scheduling](SCHEDULING.md) — Schedule a routine
6. [Examples](EXAMPLES.md) — See everything in action

### Power Users
1. [Query Automation](QUERY_AUTOMATION.md) — Smart search
2. [Translation](TRANSLATION.md) — Multi-language
3. [Data Analysis](DATA_ANALYSIS.md) — File insights
4. [FRIDAY / Vision](VISION.md) — Screen automation
5. [Suggestion Engine](SUGGESTION_ENGINE.md) — Behavior-driven suggestions
6. [Daily Briefing](DAILY_BRIEFING.md) — Morning briefing
7. [Behavior Tracking](BEHAVIOR_TRACKING.md) — Customize baselines

### Developers
1. [Architecture](ARCHITECTURE.md) — System design
2. [Implementation](IMPLEMENTATION.md) — Code details
3. [Command Priority](COMMAND_PRIORITY.md) — Priority system
4. [Voice & Rate Limiting](VOICE_AND_RATE_LIMITING.md) — AI limits and voice
5. [Reply System](REPLY_SYSTEM.md) — Adding new platforms

---

## All Documents

| File | Topic |
|------|-------|
| [ARCHITECTURE.md](ARCHITECTURE.md) | System design, data flows, component map |
| [BEHAVIOR_TRACKING.md](BEHAVIOR_TRACKING.md) | Daily tracking, usage patterns |
| [COMMAND_PRIORITY.md](COMMAND_PRIORITY.md) | Command routing priority |
| [DAILY_BRIEFING.md](DAILY_BRIEFING.md) | Morning briefing system |
| [DATA_ANALYSIS.md](DATA_ANALYSIS.md) | CSV/Excel analysis, charts, prediction |
| [EXAMPLES.md](EXAMPLES.md) | Real-world usage examples |
| [FILE_OPENER.md](FILE_OPENER.md) | File and folder opening |
| [IMPLEMENTATION.md](IMPLEMENTATION.md) | Technical implementation details |
| [INDEX.md](INDEX.md) | This file |
| [MEDIA_CONTROLS.md](MEDIA_CONTROLS.md) | Media playback and app management |
| [QUERY_AUTOMATION.md](QUERY_AUTOMATION.md) | Intent-based platform automation |
| [REPLY_SYSTEM.md](REPLY_SYSTEM.md) | WhatsApp and messaging |
| [ROUTINES.md](ROUTINES.md) | Named command sequences |
| [SCHEDULING.md](SCHEDULING.md) | Windows Task Scheduler integration |
| [SCREENSHOT.md](SCREENSHOT.md) | Screen capture with HUD exclusion |
| [SUGGESTION_ENGINE.md](SUGGESTION_ENGINE.md) | Post-execution behavior suggestions |
| [TASK_REMINDER.md](TASK_REMINDER.md) | Persistent daily task reminders with rollover |
| [TRANSLATION.md](TRANSLATION.md) | Multi-language translation |
| [VISION.md](VISION.md) | FRIDAY screen automation agent |
| [VOICE_AND_RATE_LIMITING.md](VOICE_AND_RATE_LIMITING.md) | Voice I/O, mute, rate limits |
| [YOUTUBE_SUBSCRIPTIONS.md](YOUTUBE_SUBSCRIPTIONS.md) | YouTube subscription video updates |

---

**Last updated:** 2026-05-08
**Total docs:** 20 files
**Coverage:** All features documented
