# J.A.R.V.I.S.

> **J**ust **A** **R**ather **V**ersatile **I**nterface **S**ystem — a modular AI assistant that understands your environment, remembers your workflows, executes commands, and automates your daily life.

---

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env        # add your API keys
python jarvis.py            # main entry point
```

**OS:** Windows 10/11 · **Python:** 3.10+

---

## API Keys (`.env`)

```bash
XAI_API_KEY=your_key_here       # Required — Groq (gsk_...) or xAI (xai-...)
SERPER_API_KEY=your_key_here    # Recommended — real-time search (serper.dev)
NEWS_API_KEY=your_key_here      # Optional — news headlines fallback (newsapi.org)
GROQ_API_KEY=your_key_here      # Required for VISION commands (gsk_...)
```

> YouTube subscriptions use RSS feeds — no API key needed.

---

## Features

| Feature | One-line description | Docs |
|---------|----------------------|------|
| 🚀 Startup Orchestration | 10-stage sequential boot — cinematic greeting, briefing, context restore, background activation | — |
| 💬 Dialogue Continuity | Persistent multi-turn dialogue, reference resolution (`it`, `this`, `that`), task stacking | [CONVERSATIONAL_CONTINUITY.md](Docs/CONVERSATIONAL_CONTINUITY.md) |
| 🌍 Context Engine | Real-time world model — tracks active app, workflow, media, system state, resolves vague commands | [CONTEXT_ENGINE.md](Docs/CONTEXT_ENGINE.md) |
| 🧠 Persistent Memory | Long-term session memory — remembers workflows, habits, projects, restores sessions across restarts | [PERSISTENT_MEMORY.md](Docs/PERSISTENT_MEMORY.md) |
| ⚡ Proactive Intelligence | Attention-aware assistant — break reminders, focus tracking, music hints, system warnings | [PROACTIVE_INTELLIGENCE.md](Docs/PROACTIVE_INTELLIGENCE.md) |
| 🎵 Media & App Controls | Play music, open/close apps and browser tabs, control playback | [MEDIA_CONTROLS.md](Docs/MEDIA_CONTROLS.md) |
| 📁 File & Folder Opening | Open any file or folder by name — fuzzy search across your whole system | [FILE_OPENER.md](Docs/FILE_OPENER.md) |
| 🔍 Query Automation | AI answers + auto-opens the right platform (Google, CREX, Maps, etc.) | [QUERY_AUTOMATION.md](Docs/QUERY_AUTOMATION.md) |
| 🌐 Translation | Translate between 60+ languages, auto-detects source, no API key | [TRANSLATION.md](Docs/TRANSLATION.md) |
| 📊 Data Analysis | Load CSV/Excel, get stats, generate a chart, predict next value | [DATA_ANALYSIS.md](Docs/DATA_ANALYSIS.md) |
| 💬 WhatsApp Messaging | Send messages by voice and receive AI-suggested replies for incoming ones | [REPLY_SYSTEM.md](Docs/REPLY_SYSTEM.md) |
| 👁️ Vision System | Real-time desktop awareness — understand screen content, OCR, and visual grounding | [VISION_SYSTEM.md](Docs/VISION_SYSTEM.md) |
| 📱 FRIDAY Mobile | Control your Android phone by voice — flashlight, calls, volume, Wi-Fi, battery, and more | [FRIDAY.md](Docs/FRIDAY.md) |
| 🔄 Routines | Create named multi-step command sequences and run them in one word | [ROUTINES.md](Docs/ROUTINES.md) |
| ⏰ Scheduling | Schedule any command via Windows Task Scheduler — JARVIS doesn't need to stay open | [SCHEDULING.md](Docs/SCHEDULING.md) |
| 🌅 Daily Briefing | Weather, news, and trending topics spoken once on first launch of the day | [DAILY_BRIEFING.md](Docs/DAILY_BRIEFING.md) |
| 📺 YouTube Subscriptions | Detects new uploads from your channels via RSS — no API key, no quota | [YOUTUBE_SUBSCRIPTIONS.md](Docs/YOUTUBE_SUBSCRIPTIONS.md) |
| 📋 Behavior Tracking | Tracks your start/sleep times, app habits, and gives contextual feedback | [BEHAVIOR_TRACKING.md](Docs/BEHAVIOR_TRACKING.md) |
| 💡 Suggestion Engine | One smart follow-up suggestion after every command based on your patterns | [SUGGESTION_ENGINE.md](Docs/SUGGESTION_ENGINE.md) |
| 🎤 Voice I/O | All responses spoken via Windows SAPI; say `mute`/`unmute` anytime | [VOICE_AND_RATE_LIMITING.md](Docs/VOICE_AND_RATE_LIMITING.md) |
| 📸 Screenshot | Capture the screen instantly — HUD excluded, saved with timestamp | [SCREENSHOT.md](Docs/SCREENSHOT.md) |
| 🛡️ Self-Healing | Watchdog monitors all background services, auto-restarts dead threads | [SELF_HEALING.md](Docs/SELF_HEALING.md) |
| 🧬 Emotional Intelligence | Detects frustration and urgency, adapts tone and verbosity automatically | [EMOTIONAL_INTELLIGENCE.md](Docs/EMOTIONAL_INTELLIGENCE.md) |

---

## How to Use JARVIS

Type any command at the `INPUT >` prompt. No special syntax — plain English.

```
INPUT > play halka halka
INPUT > open instagram
INPUT > no wait, spotify
INPUT > search for Interstellar
INPUT > play it
INPUT > close it
INPUT > what's the weather?
INPUT > translate hello to hindi
INPUT > analyze sales.csv
INPUT > vision click the login button
INPUT > friday turn on flashlight
INPUT > friday call mom
INPUT > set routine work mode
INPUT > schedule open youtube everyday at 21:00
INPUT > pause this
INPUT > open what i was working on
INPUT > continue my coding session
INPUT > goodnight jarvis
```

Full command reference → [Docs/EXAMPLES.md](Docs/EXAMPLES.md)  
Command routing priority → [Docs/COMMAND_PRIORITY.md](Docs/COMMAND_PRIORITY.md)

---

## Project Structure

```
J.A.R.V.I.S/
├── jarvis.py               # Main entry point
├── jarvis_hud.py           # Persistent HUD overlay widget
├── run_jarvis.bat          # Windows launcher
├── requirements.txt
├── .env                    # API keys (never commit)
├── .env.example            # API key template
│
├── core/                   # Intelligence layer
│   ├── event_bus.py        # Pub/sub event bus
│   ├── startup_orchestrator.py  # 10-stage boot pipeline
│   ├── startup_guard.py    # Boot-time speech deferral
│   ├── ambient.py          # Presence & focus awareness
│   ├── dialogue_state.py   # Conversation history & task stack
│   ├── emotional.py        # Frustration & urgency detection
│   ├── operational.py      # Execution tracing & health monitoring
│   ├── personality.py      # Adaptive tone & verbosity
│   ├── self_healing.py     # Watchdog, retry, resource guard
│   └── system_integration.py  # Window, process, file, IDE control
│
├── Modules/                # Feature modules
│   ├── ai.py               # Intent routing & chat (Groq/xAI/Ollama)
│   ├── behavior.py         # Habit analysis & recommendations
│   ├── context_engine.py   # Real-time world model
│   ├── persistent_memory.py # Session snapshots & habit memory
│   ├── proactive_intelligence.py  # Break reminders, focus alerts
│   ├── launcher.py         # Intent-classified app/file/URL opener
│   ├── executor.py         # Command execution
│   ├── media.py            # Media playback control
│   ├── parser.py           # Command parsing
│   ├── search.py           # Serper & NewsAPI wrappers
│   ├── system.py           # OS operations
│   ├── routine.py          # Routine sequences
│   ├── action_context.py   # Short-term action memory
│   ├── voice_input.py      # STT engine (Whisper + SpeechRecognition)
│   ├── whatsapp.py         # WhatsApp messaging
│   ├── whatsapp_listener.py # Background notification listener
│   ├── RSSextractor.py     # YouTube channel ID tool
│   └── colors.py           # Terminal color constants
│
├── VISION/                 # Screen awareness system
│   ├── agent.py            # Vision agent coordinator
│   ├── ai_brain.py         # Groq vision model integration
│   ├── monitor.py          # Background screen capture (1/sec)
│   ├── screen.py           # Screen capture & cursor overlay
│   ├── accessibility.py    # Windows UI Automation tree
│   ├── ocr.py              # Tesseract OCR engine
│   ├── actions.py          # Click, type, scroll execution
│   ├── context.py          # Visual workflow inference
│   ├── memory.py           # Screenshot memory management
│   └── config.py           # Vision configuration
│
├── FRIDAY/                 # Mobile subsystem
│   └── friday_core/
│       ├── agent.py        # Top-level interface (used by jarvis.py)
│       ├── websocket_server.py  # FastAPI WebSocket server
│       ├── command_router.py   # NL → structured action mapping
│       ├── device_registry.py  # Connected device tracking
│       ├── protocol.py         # JSON message schema
│       ├── telemetry_store.py  # Battery/Wi-Fi cache
│       ├── notification_store.py  # Phone notification cache
│       └── config.py           # FRIDAY configuration
│
├── Docs/                   # Documentation
│   └── INDEX.md            # Full feature index
│
└── Logs/                   # Runtime data (local only)
    ├── memory.json         # Preferences & usage stats
    ├── sessions.json       # Session snapshots
    ├── logs.json           # Command history
    ├── routines.json       # Saved routines
    ├── hud_position.json   # HUD window position
    └── event_history.jsonl # Event bus log
```

---

## VISION System

The VISION System gives JARVIS real-time visual awareness of your desktop.

```
INPUT > vision what is on my screen?
INPUT > vision read the text in this window
INPUT > vision click the login button
INPUT > vision open word and type hello world
```

JARVIS captures your screen, uses the Groq vision model to understand what it sees, and combines it with Windows Accessibility data for precise element targeting.

Requires `GROQ_API_KEY` in `.env`. Full guide → [Docs/VISION_SYSTEM.md](Docs/VISION_SYSTEM.md)

---

## FRIDAY Mobile

FRIDAY lets you control your Android phone by voice through JARVIS.

```
INPUT > friday turn on flashlight
INPUT > friday call mom
INPUT > friday battery
INPUT > friday set alarm for 7am
INPUT > friday wifi off
INPUT > friday test
```

The FRIDAY app on your phone connects to JARVIS over Wi-Fi via WebSocket. Full guide → [Docs/FRIDAY.md](Docs/FRIDAY.md)

---

## Configuration

### Behavior Baselines (`Logs/memory.json`)

```json
{
  "base_start_time": "14:00",
  "base_sleep_time": "00:00"
}
```

Set these to your actual daily schedule so JARVIS knows when you're early, on time, or late.

### YouTube Channels (`Logs/memory.json`)

```bash
python Modules/RSSextractor.py    # prints UC... IDs for any YouTube URL you provide
```

```json
{
  "youtube_channels": [
    "UCo8bcnLyZH8tBIH9V1mLgqQ",
    "UCldiyVKQMpFBMiMkMEYFnEg"
  ]
}
```

---

## Privacy

All data stays local. Nothing is transmitted except query text to your configured API endpoints.

| Data | Stored in | Sent? |
|------|-----------|-------|
| Commands & usage | `Logs/memory.json` | Never |
| Logs | `Logs/logs.json` | Never |
| Session snapshots | `Logs/sessions.json` | Never |
| Routines | `Logs/routines.json` | Never |
| API keys | `.env` | Only to the configured endpoint |
| Query text | — | Only when querying Serper / Groq / xAI |

---

## Documentation

Full index → [Docs/INDEX.md](Docs/INDEX.md)

| File | Topic |
|------|-------|
| [Docs/ARCHITECTURE.md](Docs/ARCHITECTURE.md) | System design and data flows |
| [Docs/IMPLEMENTATION.md](Docs/IMPLEMENTATION.md) | Technical implementation details |
| [Docs/COMMAND_PRIORITY.md](Docs/COMMAND_PRIORITY.md) | Command routing priority |
| [Docs/EXAMPLES.md](Docs/EXAMPLES.md) | Real-world usage examples |
| [Docs/FRIDAY.md](Docs/FRIDAY.md) | FRIDAY mobile subsystem |
| [Docs/VISION_SYSTEM.md](Docs/VISION_SYSTEM.md) | Real-time desktop awareness |
| [Docs/CONTEXT_ENGINE.md](Docs/CONTEXT_ENGINE.md) | World model & workflow detection |
| [Docs/PERSISTENT_MEMORY.md](Docs/PERSISTENT_MEMORY.md) | Long-term session memory |
| [Docs/PROACTIVE_INTELLIGENCE.md](Docs/PROACTIVE_INTELLIGENCE.md) | Attention management & proactive alerts |
| [Docs/MEDIA_CONTROLS.md](Docs/MEDIA_CONTROLS.md) | Media and app commands |
| [Docs/REPLY_SYSTEM.md](Docs/REPLY_SYSTEM.md) | WhatsApp send + intelligence |
| [Docs/ROUTINES.md](Docs/ROUTINES.md) | Command sequences |
| [Docs/SCHEDULING.md](Docs/SCHEDULING.md) | Task scheduling |
| [Docs/DAILY_BRIEFING.md](Docs/DAILY_BRIEFING.md) | Morning briefing |
| [Docs/YOUTUBE_SUBSCRIPTIONS.md](Docs/YOUTUBE_SUBSCRIPTIONS.md) | YouTube subscription updates |

---

## Acknowledgments

Groq · xAI · Google Translate · Serper · NewsAPI · feedparser · Ollama / TinyLlama · Windows SAPI · FastAPI · Flutter

---

**Made with ❤️ for productivity and automation**

📬 **Contact:** [techcoddy@gmail.com](mailto:techcoddy@gmail.com)
