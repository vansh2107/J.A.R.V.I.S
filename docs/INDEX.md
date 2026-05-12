# JARVIS Documentation Index

Complete guide to all JARVIS features and technical documentation.

---

## User Guides

### System Architecture

#### [Architecture](ARCHITECTURE.md)
Complete system design, data flows, and component map.

### Core Features

#### Startup Orchestration
10-stage sequential boot pipeline that eliminates race conditions between modules and background services.
- Strict stage ordering: Booting → Greeting → Briefing → Tasks → Context → Stats → Content → Ready → Background → Idle
- Startup Guard defers non-critical `jarvis_say()` output during boot
- Events published: `SystemBootStarted`, `GreetingCompleted`, `BriefingCompleted`, `StartupSequenceCompleted`
- Implementation: `core/startup_orchestrator.py`, `core/startup_guard.py`

#### [Context Engine](CONTEXT_ENGINE.md)
Real-time world model — continuously tracks your digital environment and infers context.
- Active app, window title, browser tab detection
- Media playback state via Windows SMTC (Spotify, YouTube, VLC)
- Workflow inference: coding, gaming, studying, watching, designing, and more
- Vague command resolution: `pause this`, `open what I was working on`, `continue my coding session`
- Proactive alerts: low battery, coding streaks, distraction detection
- Event bus: AppChanged, MediaStarted, WorkflowChanged, UserIdle, BatteryLow

#### [Persistent Memory](PERSISTENT_MEMORY.md)
Long-term memory that persists across restarts — habits, sessions, projects.
- Session snapshots saved on shutdown, restored on startup
- Habit analysis from logs: app co-occurrence, time-of-day patterns, preferred browser
- Named project memory: auto-detects and saves active project from window title
- Resume suggestions: "You were coding 8h ago, Boss. Want to resume?"
- Companion app hints: "You usually open jarvis.docx alongside kiro, Boss."
- Powers: `continue where I left off`, `resume yesterday's work`, `open my coding setup`

#### [System Integration](SYSTEM_INTEGRATION.md)
Deep operational control and awareness across the OS, apps, files, and devices.
- Smart App Launching: Focus existing window or launch new instance
- Process Management: List running apps, kill processes, force-terminate distractions
- IDE Integration: Deep VS Code support for projects and files
- Window Control: Focus, minimize, and restore windows by title
- Hardware Control: System volume and hardware state awareness

#### [Operational Awareness](OPERATIONAL_AWARENESS.md)
Continuous self-monitoring and transparent execution tracking for intelligent operational reliability.
- Execution Tracing: Full-stack lifecycle tracking of every command via correlation IDs
- Agent Heartbeats: Real-time health, status, and latency monitoring of all specialized agents
- Failure Analysis: Intelligent root-cause identification and clear, actionable feedback
- System Health: Aggregated CPU, RAM, and event bus telemetry
- Transparency: Step-by-step communication of complex multi-agent workflows

#### [Self-Healing Infrastructure](SELF_HEALING.md)
Autonomous failure detection, recovery, and long-runtime stability.
- Watchdog: monitors all background services every 5 s, restarts dead threads automatically
- Recovery levels: silent → log → notify user → safe mode → critical (5 escalation tiers)
- Safe mode: slows non-critical services when CPU/RAM is strained
- RetryExecutor: exponential-backoff retry for any callable
- StateSnapshot: crash-recovery state persistence to `logs/snapshots.json`
- ResourceGuard: CPU/RAM threshold monitoring, auto safe-mode activation
- Command: `system health` / `diagnostics`

#### [Emotional Intelligence](EMOTIONAL_INTELLIGENCE.md)
Controlled, restrained emotional adaptation for friction-less interaction.
- Frustration Detection: Analyzes command repetition and failures to infer stress
- Adaptive Tone: Switches to `analytical` and `concise` modes during frustration
- Urgency Awareness: Detects rushed states and reduces verbosity to 1-5 words
- Emotional Restraint: Strict professional boundaries — no manipulative or fake empathy
- Interaction Pacing: Adjusts timing and interruptions based on inferred mood

#### [Proactive Intelligence](PROACTIVE_INTELLIGENCE.md)
Attention-aware proactive assistant — observes, infers, and assists at the right moment.
- Attention state tracking: focused / working / gaming / meeting / idle / relaxed
- All alerts gated by attention state — no interruptions during gaming or meetings
- Break reminders: designing (90min), writing (90min), studying (60min), coding (120min)
- Music suggestion: hints when you habitually play music during a workflow
- System warnings: CPU ≥ 90%, RAM ≥ 90%
- Late-night check: warns after midnight if still active
- Ignore learning: reduces suggestion frequency if you repeatedly ignore it

#### [Ambient Intelligence](AMBIENT_INTELLIGENCE.md)
Continuous environmental, presence, and focus awareness for natural companion behavior.
- Presence detection: `active`, `idle`, `away`, `returned`
- Focus awareness: `deep_work`, `focused`, `casual`
- Interruption sensitivity: Knows when it's okay to speak
- Adaptive behavior: Automatically adjusts tone, verbosity, and notifications
- Smart silence: Chooses quiet adaptation over invasive commentary

#### [Media & App Controls](MEDIA_CONTROLS.md)
Play music, open/close apps, control playback.
- Natural language commands
- Smart tab reuse, auto-minimize
- 55+ pre-mapped web apps
- Intent-aware close (tab vs app vs process)

#### [Intelligent Launcher](LAUNCHER.md)
Intent-classified app, file, and URL opening.
- Classifies every "open X" into APP / FILE / WEB / FOLLOWUP before executing
- URL detection at Priority 0.5 — domain names never reach file search
- 7-step app launch priority: LocalAppCache → WINDOWS_APPS → legacy path → web fallback
- Follow-up memory: "open it" re-opens the last entity
- Commands: `open spotify app`, `open lovable.dev in chrome`, `open it`

#### [Action Context Memory](ACTION_CONTEXT.md)
Structured short-term operational memory for follow-up command resolution.
- Pending actions: WHATSAPP_REPLY, TASK_CONFIRMATION, MEDIA_PLAY, APP_LAUNCH, FILE_OPEN, and more
- Follow-up phrases: "send it", "open it", "play that", "close it", "reply to him"
- Expiry-aware: each action type has its own timeout (1–10 min)
- Priority rules: high-priority confirmations protected from being overwritten
- Session context: active app, media, chat, URL, file — kept live by context engine events
- Command: `context status` / `pending action`

#### [HUD](HUD.md)
Persistent always-on overlay widget with state machine, system stats, and mic button.
- 6-state machine: IDLE → LISTENING → THINKING → EXECUTING → SUCCESS → ERROR → IDLE
- Always-visible stats bar: CPU, GPU, battery with colour-coded fill bars
- Mic button: click to speak, auto-submits without confirmation
- Transient layer clears automatically after SUCCESS/ERROR
- Drag to reposition, position saved across restarts

#### [Voice Input](VOICE_INPUT.md)
Shared voice engine used by both terminal (Ctrl+L) and HUD mic button.
- Single `VoiceInputManager` singleton — no duplicate STT logic
- Terminal mode: captures speech, puts in buffer for manual confirmation
- HUD mode: captures speech, auto-submits instantly
- States: ADJUSTING → LISTENING → PROCESSING → IDLE/ERROR
- Spam prevention: only one session at a time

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
- `modules/RSSextractor.py` tool to get channel IDs from any YouTube URL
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

#### [Vision System](VISION_SYSTEM.md)
Real-time desktop awareness — understand screen content, OCR, and visual grounding.
- Continuous screen monitoring with cursor tracking
- Windows UI Automation (Accessibility Tree) integration
- Hybrid OCR (Tesseract + AI Vision)
- Visual grounding: "Click the blue button"
- Workflow inference from screen context
- Screenshot memory management with auto-cleanup
- Multi-monitor support
- Implementation: `VISION/` folder

#### [FRIDAY Mobile](FRIDAY.md)
Control your Android phone by voice through JARVIS over Wi-Fi.
- Flashlight, calls, SMS, volume, brightness, Wi-Fi, Bluetooth, hotspot, DND
- Battery status from live telemetry cache (no round-trip needed)
- Phone notification forwarding to JARVIS
- Alarm and timer setting
- App launching on phone
- Media controls (play, pause, next, previous)
- Connectivity test: `friday test`
- Implementation: `FRIDAY/friday_core/`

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

**Use the Vision System for desktop awareness**
→ [Vision System](VISION_SYSTEM.md)
```
> what's on my screen?
> read the error message
> click the 'Submit' button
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
| **Startup Orchestration** | Auto (boot sequence) | No | No |
| **Context Engine** | `pause this` / `open what I was working on` | No | No |
| **Persistent Memory** | `continue where I left off` / `resume yesterday's work` | No | No |
| **Proactive Intelligence** | Auto (background) — break reminders, focus alerts, music hints | No | No |
| **Self-Healing** | Auto (background) + `system health` | No | No |
| **Action Context Memory** | `send it` / `open it` / `play that` / `close it` | No | No |
| **HUD** | Always-on overlay + mic button | No | No |
| **Voice Input** | Ctrl+L / HUD mic button | No | No |
| **Intelligent Launcher** | `open X` / `open X in Y` / `open X app` | No | No |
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
| YouTube subscriptions | Auto on startup + every 30 min | No | No |
| Screenshot | `take screenshot` / `capture screen` | No | No |
| **Vision System** | `what's on screen?` / `vision click ...` | Yes | Yes (Groq) |
| **Voice + Vision** | `vision click this` / `vision read here` | Yes | Yes (Groq) |
| **FRIDAY Mobile** | `friday turn on flashlight` / `friday call mom` / `friday battery` | No | No |
| **Ambient Intelligence** | Auto (background) — presence, focus, silent adaptation | No | No |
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
4. [Vision System](VISION_SYSTEM.md) — Desktop awareness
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
| [ACTION_CONTEXT.md](ACTION_CONTEXT.md) | Structured action memory, follow-up resolution, pending actions |
| [AMBIENT_INTELLIGENCE.md](AMBIENT_INTELLIGENCE.md) | Continuous environment, presence, and focus awareness |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System design, data flows, component map |
| [BEHAVIOR_TRACKING.md](BEHAVIOR_TRACKING.md) | Daily tracking, usage patterns |
| [COMMAND_PRIORITY.md](COMMAND_PRIORITY.md) | Command routing priority — all layers |
| [CONTEXT_ENGINE.md](CONTEXT_ENGINE.md) | World model, workflow detection, vague command resolution |
| [CONVERSATIONAL_CONTINUITY.md](CONVERSATIONAL_CONTINUITY.md) | Persistent multi-turn dialogue, reference resolution |
| [DAILY_BRIEFING.md](DAILY_BRIEFING.md) | Morning briefing system |
| [DATA_ANALYSIS.md](DATA_ANALYSIS.md) | CSV/Excel analysis, charts, prediction |
| [DIALOGUE_STACK.md](DIALOGUE_STACK.md) | Technical task stack & interruption management |
| [EMOTIONAL_INTELLIGENCE.md](EMOTIONAL_INTELLIGENCE.md) | Stress-aware tone and interaction adaptation |
| [EVENT_BUS.md](EVENT_BUS.md) | Scalable, real-time asynchronous communication |
| [EXAMPLES.md](EXAMPLES.md) | Real-world usage examples |
| [FRIDAY.md](FRIDAY.md) | FRIDAY mobile subsystem — phone control over Wi-Fi |
| [HUD.md](HUD.md) | Persistent overlay widget, state machine, stats bar, mic button |
| [IMPLEMENTATION.md](IMPLEMENTATION.md) | Technical implementation details |
| [INDEX.md](INDEX.md) | This file |
| [LAUNCHER.md](LAUNCHER.md) | Intent-classified app, file, and URL opening |
| [MEDIA_CONTROLS.md](MEDIA_CONTROLS.md) | Media playback and app management |
| [OPERATIONAL_AWARENESS.md](OPERATIONAL_AWARENESS.md) | Self-aware execution tracking and health monitoring |
| [PERSISTENT_MEMORY.md](PERSISTENT_MEMORY.md) | Long-term session memory, habits, project memory, session restore |
| [PERSONALITY_LAYER.md](PERSONALITY_LAYER.md) | Adaptive tone, humor, and behavioral consistency |
| [PROACTIVE_INTELLIGENCE.md](PROACTIVE_INTELLIGENCE.md) | Attention management, focus tracking, proactive alerts, ignore learning |
| [QUERY_AUTOMATION.md](QUERY_AUTOMATION.md) | Intent-based platform automation |
| [REPLY_SYSTEM.md](REPLY_SYSTEM.md) | WhatsApp and messaging |
| [ROUTINES.md](ROUTINES.md) | Named command sequences |
| [SCHEDULING.md](SCHEDULING.md) | Windows Task Scheduler integration |
| [SCREENSHOT.md](SCREENSHOT.md) | Screen capture with HUD exclusion |
| [SELF_HEALING.md](SELF_HEALING.md) | Autonomous failure detection, recovery, safe mode, watchdog |
| [SUGGESTION_ENGINE.md](SUGGESTION_ENGINE.md) | Post-execution behavior suggestions |
| [SYSTEM_INTEGRATION.md](SYSTEM_INTEGRATION.md) | Deep OS, app, and hardware control |
| [TASK_REMINDER.md](TASK_REMINDER.md) | Persistent daily task reminders with rollover |
| [TRANSLATION.md](TRANSLATION.md) | Multi-language translation |
| [VISION_SYSTEM.md](VISION_SYSTEM.md) | Vision system, OCR, accessibility, visual grounding |
| [VOICE_AND_RATE_LIMITING.md](VOICE_AND_RATE_LIMITING.md) | Voice I/O, mute, rate limits |
| [VOICE_INPUT.md](VOICE_INPUT.md) | Shared voice engine, HUD mic button, terminal Ctrl+L |
| [VOICE_VISION_INTEGRATION.md](VOICE_VISION_INTEGRATION.md) | Spoken commands referencing on-screen content |
| [YOUTUBE_SUBSCRIPTIONS.md](YOUTUBE_SUBSCRIPTIONS.md) | YouTube subscription video updates |

---

**Last updated:** 2026-05-12
**Total docs:** 40 files
**Coverage:** All features documented
