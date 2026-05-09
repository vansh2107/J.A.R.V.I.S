# J.A.R.V.I.S.

> **J**ust **A** **R**ather **V**ersatile **I**nterface **S**ystem — a modular Multi-Agent AI assistant that understands your environment, remembers your workflows, executes commands, and automates your daily life.

---

## 🏗️ Multi-Agent Architecture

JARVIS runs on a distributed intelligence model with 11 specialized agents.  
See [MULTI_AGENT_ARCHITECTURE.md](MULTI_AGENT_ARCHITECTURE.md) for full details.

---

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env        # add your API keys
python jarvis.py            # main entry point
```

**OS:** Windows 10/11 · **Python:** 3.8+

---

## API Keys (`.env`)

```bash
XAI_API_KEY=your_key_here       # Required — Groq (gsk_...) or xAI (xai-...)
SERPER_API_KEY=your_key_here    # Recommended — real-time search (serper.dev)
NEWS_API_KEY=your_key_here      # Optional — news headlines fallback (newsapi.org)
GROQ_API_KEY=your_key_here      # Required for FRIDAY vision commands (gsk_...)
```

> YouTube subscriptions use RSS feeds — no API key needed.

---

## Features

| Feature | One-line description | Docs |
|---------|----------------------|------|
| 🚀 Startup Orchestration | 13-phase sequential boot sequence — eliminates race conditions, cinematic and reliable | — |
| 💬 Dialogue Continuity | Persistent multi-turn dialogue, reference resolution (it, this, that), and task stacking/interruption recovery | [CONVERSATIONAL_CONTINUITY.md](docs/CONVERSATIONAL_CONTINUITY.md) |
| 🌍 Context Engine | Real-time world model — tracks active app, workflow, media, system state, resolves vague commands | [CONTEXT_ENGINE.md](docs/CONTEXT_ENGINE.md) |
| 🧠 Persistent Memory | Long-term session memory — remembers workflows, habits, projects, restores sessions across restarts | [PERSISTENT_MEMORY.md](docs/PERSISTENT_MEMORY.md) |
| ⚡ Proactive Intelligence | Attention-aware assistant — break reminders, focus tracking, music hints, system warnings, ignore learning | [PROACTIVE_INTELLIGENCE.md](docs/PROACTIVE_INTELLIGENCE.md) |
| 🎵 Media & App Controls | Play music, open/close apps and browser tabs, control playback | [MEDIA_CONTROLS.md](docs/MEDIA_CONTROLS.md) |
| 📁 File & Folder Opening | Open any file or folder by name — fuzzy search across your whole system | [FILE_OPENER.md](docs/FILE_OPENER.md) |
| 🔍 Query Automation | AI answers + auto-opens the right platform (Google, CREX, Maps, etc.) | [QUERY_AUTOMATION.md](docs/QUERY_AUTOMATION.md) |
| 🌐 Translation | Translate between 60+ languages, auto-detects source, no API key | [TRANSLATION.md](docs/TRANSLATION.md) |
| 📊 Data Analysis | Load CSV/Excel, get stats, generate a chart, predict next value | [DATA_ANALYSIS.md](docs/DATA_ANALYSIS.md) |
| 💬 WhatsApp Messaging | Send messages by voice and receive AI-suggested replies for incoming ones | [REPLY_SYSTEM.md](docs/REPLY_SYSTEM.md) |
| 👁️ Vision System | Real-time desktop awareness — understand screen content, OCR, and visual grounding | [VISION_SYSTEM.md](docs/VISION_SYSTEM.md) |
| 🔄 Routines | Create named multi-step command sequences and run them in one word | [ROUTINES.md](docs/ROUTINES.md) |
| ⏰ Scheduling | Schedule any command via Windows Task Scheduler — JARVIS doesn't need to stay open | [SCHEDULING.md](docs/SCHEDULING.md) |
| 🌅 Daily Briefing | Weather, news, and trending topics spoken once on first launch of the day | [DAILY_BRIEFING.md](docs/DAILY_BRIEFING.md) |
| 📺 YouTube Subscriptions | Detects new uploads from your channels via RSS — no API key, no quota | [YOUTUBE_SUBSCRIPTIONS.md](docs/YOUTUBE_SUBSCRIPTIONS.md) |
| 📋 Behavior Tracking | Tracks your start/sleep times, app habits, and gives contextual feedback | [BEHAVIOR_TRACKING.md](docs/BEHAVIOR_TRACKING.md) |
| 💡 Suggestion Engine | One smart follow-up suggestion after every command based on your patterns | [SUGGESTION_ENGINE.md](docs/SUGGESTION_ENGINE.md) |
| 🎤 Voice I/O | All responses spoken via Windows SAPI; say `mute`/`unmute` anytime | [VOICE_AND_RATE_LIMITING.md](docs/VOICE_AND_RATE_LIMITING.md) |
| 📸 Screenshot | Capture the screen instantly — HUD excluded, saved with timestamp | [SCREENSHOT.md](docs/SCREENSHOT.md) |

---

## How to Use JARVIS

Type any command at the `INPUT >` prompt. No special syntax — plain English.

```
INPUT > play halka halka
INPUT > open instagram
INPUT > no wait, spotify             # Correction handling
INPUT > search for Interstellar
INPUT > play it                      # Reference resolution
INPUT > close it                     # Active context resolution
INPUT > compose a reply to John
INPUT > wait, what's the weather?    # Interruption
INPUT > make it shorter              # Refinement loop
INPUT > click the login button
INPUT > set routine work mode
INPUT > schedule open youtube everyday at 21:00
INPUT > pause this
INPUT > open what i was working on
INPUT > continue my coding session
INPUT > goodnight jarvis
```

Full command reference → [docs/EXAMPLES.md](docs/EXAMPLES.md)  
Command routing priority → [docs/COMMAND_PRIORITY.md](docs/COMMAND_PRIORITY.md)

---

## Included Tools

### `agents/` — Specialized Multi-Agent Pool
JARVIS's brain is split into 11 specialized agents:
- **VisionAgent**: Real-time screen awareness, OCR, and element grounding.
- **ReasoningAgent**: Planning, intent detection, and multi-step coordination.
- **ActionAgent**: System execution, media control, and browser automation.
- **ContextAgent**: Real-time world model and attention tracking.
- **MemoryAgent**: Long-term persistence and habit analysis.
- **NotificationAgent**: Message monitoring and reply intelligence.
- **WorkflowAgent**: Routine execution and scheduling.
- **SearchAgent**: Deep research and information retrieval.
- **SecurityAgent**: Access control and safety enforcement.
- **ProactiveAgent**: Habit-based suggestions and companion prompts.
- **TestingAgent**: Central testing infrastructure (sub-engines in development).

### `vision/` — Screen Awareness System
A suite of modules for desktop awareness:
- `monitor.py`: Background high-speed screen capture.
- `accessibility.py`: Windows UI Automation (Accessibility Tree) integration.
- `ocr.py`: Hybrid text extraction.
- `context.py`: Visual workflow inference.

---

## Vision System

The Vision System provides JARVIS with real-time visual awareness of your desktop.

```
INPUT > what is on my screen?
INPUT > read the text in this window
INPUT > find the 'login' button
INPUT > click the blue icon in the center
```

JARVIS captures your screen, uses the Groq vision model to understand what it sees, and combines it with Windows Accessibility data for precise targeting.

Requires `GROQ_API_KEY` in `.env`. Full guide → [docs/VISION_SYSTEM.md](docs/VISION_SYSTEM.md)

---

## Configuration

### Behavior Baselines (`logs/memory.json`)

```json
{
  "base_start_time": "14:00",
  "base_sleep_time": "00:00"
}
```

Set these to your actual daily schedule so JARVIS knows when you're early, on time, or late.

### YouTube Channels (`logs/memory.json`)

```bash
python modules/RSSextractor.py    # prints UC... IDs for any YouTube URL you provide
```

```json
{
  "youtube_channels": [
    "UCo8bcnLyZH8tBIH9V1mLgqQ",
    "UCldiyVKQMpFBMiMkMEYFnEg"
  ]
}
```

### Optional Extras

```bash
pip install pandas matplotlib scikit-learn openpyxl   # data analysis (included in requirements.txt)
pip install SpeechRecognition PyAudio                  # voice input (included in requirements.txt)
ollama run tinyllama                                   # local AI fallback
```

---

## Privacy

All data stays local. Nothing is transmitted except query text to your configured API endpoints.

| Data | Stored in | Sent? |
|------|-----------|-------|
| Commands & usage | `logs/memory.json` | Never |
| Logs | `logs/logs.json` | Never |
| Session snapshots | `logs/sessions.json` | Never |
| Routines | `logs/routines.json` | Never |
| Agents Logic | `agents/` | Never |
| Core Modules | `modules/` | Never |
| API keys | `.env` | Only to the configured endpoint |
| Query text | — | Only when querying Serper / Groq / xAI |

---

## Documentation

| File | Topic |
|------|-------|
| [docs/CONTEXT_ENGINE.md](docs/CONTEXT_ENGINE.md) | World model, workflow detection, vague command resolution |
| [docs/PERSISTENT_MEMORY.md](docs/PERSISTENT_MEMORY.md) | Long-term session memory, habits, project memory, session restore |
| [docs/PROACTIVE_INTELLIGENCE.md](docs/PROACTIVE_INTELLIGENCE.md) | Attention management, focus tracking, proactive alerts |
| [docs/INDEX.md](docs/INDEX.md) | Full documentation index and feature matrix |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design and data flows |
| [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md) | Technical implementation details |
| [docs/COMMAND_PRIORITY.md](docs/COMMAND_PRIORITY.md) | Command routing priority |
| [docs/EXAMPLES.md](docs/EXAMPLES.md) | Real-world usage examples |
| [docs/MEDIA_CONTROLS.md](docs/MEDIA_CONTROLS.md) | Media and app commands |
| [docs/FILE_OPENER.md](docs/FILE_OPENER.md) | File and folder opening |
| [docs/QUERY_AUTOMATION.md](docs/QUERY_AUTOMATION.md) | Intent-based search automation |
| [docs/TRANSLATION.md](docs/TRANSLATION.md) | Multi-language translation |
| [docs/DATA_ANALYSIS.md](docs/DATA_ANALYSIS.md) | CSV/Excel analysis |
| [docs/VISION_SYSTEM.md](docs/VISION_SYSTEM.md) | Real-time desktop awareness |
| [docs/REPLY_SYSTEM.md](docs/REPLY_SYSTEM.md) | WhatsApp send + intelligence |
| [docs/ROUTINES.md](docs/ROUTINES.md) | Command sequences |
| [docs/SCHEDULING.md](docs/SCHEDULING.md) | Task scheduling |
| [docs/DAILY_BRIEFING.md](docs/DAILY_BRIEFING.md) | Morning briefing |
| [docs/YOUTUBE_SUBSCRIPTIONS.md](docs/YOUTUBE_SUBSCRIPTIONS.md) | YouTube subscription updates |
| [docs/BEHAVIOR_TRACKING.md](docs/BEHAVIOR_TRACKING.md) | Habit tracking |
| [docs/SUGGESTION_ENGINE.md](docs/SUGGESTION_ENGINE.md) | Post-execution suggestions |
| [docs/SCREENSHOT.md](docs/SCREENSHOT.md) | Screen capture with HUD exclusion |
| [docs/VOICE_AND_RATE_LIMITING.md](docs/VOICE_AND_RATE_LIMITING.md) | Voice I/O and rate limits |

---

## Acknowledgments

Groq / xAI · Google Translate · Serper · NewsAPI · feedparser · Ollama / TinyLlama · Windows SAPI

---

**Made with ❤️ for productivity and automation**

📬 **Contact:** [techcoddy@gmail.com](mailto:techcoddy@gmail.com)
