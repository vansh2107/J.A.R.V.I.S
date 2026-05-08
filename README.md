# J.A.R.V.I.S.

> **J**ust **A** **R**ather **V**ersatile **I**nterface **S**ystem — a fast, voice-enabled Windows AI assistant that executes commands, answers questions, monitors WhatsApp, tracks habits, and automates your daily workflow.

---

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env        # add your API keys
python jarvis.py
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
| 🎵 Media & App Controls | Play music, open/close apps and browser tabs, control playback | [MEDIA_CONTROLS.md](docs/MEDIA_CONTROLS.md) |
| 📁 File & Folder Opening | Open any file or folder by name — fuzzy search across your whole system | [FILE_OPENER.md](docs/FILE_OPENER.md) |
| 🔍 Query Automation | AI answers + auto-opens the right platform (Google, CREX, Maps, etc.) | [QUERY_AUTOMATION.md](docs/QUERY_AUTOMATION.md) |
| 🌐 Translation | Translate between 60+ languages, auto-detects source, no API key | [TRANSLATION.md](docs/TRANSLATION.md) |
| 📊 Data Analysis | Load CSV/Excel, get stats, generate a chart, predict next value | [DATA_ANALYSIS.md](docs/DATA_ANALYSIS.md) |
| 💬 WhatsApp Messaging | Send messages by voice and receive AI-suggested replies for incoming ones | [REPLY_SYSTEM.md](docs/REPLY_SYSTEM.md) |
| 👁️ FRIDAY / Vision | Screen automation — describe a task, FRIDAY clicks and types for you | [VISION.md](docs/VISION.md) |
| 🔄 Routines | Create named multi-step command sequences and run them in one word | [ROUTINES.md](docs/ROUTINES.md) |
| ⏰ Scheduling | Schedule any command via Windows Task Scheduler — JARVIS doesn't need to stay open | [SCHEDULING.md](docs/SCHEDULING.md) |
| 🌅 Daily Briefing | Weather, news, and trending topics spoken once on first launch of the day | [DAILY_BRIEFING.md](docs/DAILY_BRIEFING.md) |
| 📺 YouTube Subscriptions | Detects new uploads from your channels via RSS — no API key, no quota | [YOUTUBE_SUBSCRIPTIONS.md](docs/YOUTUBE_SUBSCRIPTIONS.md) |
| 🧠 Behavior Tracking | Tracks your start/sleep times, app habits, and gives contextual feedback | [BEHAVIOR_TRACKING.md](docs/BEHAVIOR_TRACKING.md) |
| 💡 Suggestion Engine | One smart follow-up suggestion after every command based on your patterns | [SUGGESTION_ENGINE.md](docs/SUGGESTION_ENGINE.md) |
| 🎤 Voice I/O | All responses spoken via Windows SAPI; say `mute`/`unmute` anytime | [VOICE_AND_RATE_LIMITING.md](docs/VOICE_AND_RATE_LIMITING.md) |
| 📸 Screenshot | Capture the screen instantly — HUD excluded, saved with timestamp | [SCREENSHOT.md](docs/SCREENSHOT.md) |

---

## How to Use JARVIS

Type any command at the `INPUT >` prompt. No special syntax — plain English.

```
INPUT > play halka halka
INPUT > open instagram
INPUT > close whatsapp
INPUT > reply to adish that bhai aa ja
INPUT > ipl score today
INPUT > translate hola to english
INPUT > analyze sales.csv
INPUT > take screenshot
INPUT > friday open word and type hello world
INPUT > friday what's on screen
INPUT > set routine work mode
INPUT > schedule open youtube everyday at 21:00
INPUT > mute
INPUT > goodnight jarvis
```

Full command reference → [docs/EXAMPLES.md](docs/EXAMPLES.md)  
Command routing priority → [docs/COMMAND_PRIORITY.md](docs/COMMAND_PRIORITY.md)

---

## Included Tools

### `jarvis_hud.py` — Heads-Up Display
A floating always-on-top overlay window that shows the last JARVIS command and response on your screen. Starts automatically with JARVIS. You can also type commands directly into the HUD. No setup needed — it runs as part of `jarvis.py`.

### `RSSextractor.py` — YouTube Channel ID Extractor
A standalone utility that extracts the `UC...` channel ID from any YouTube URL (handle, video, or direct channel link). Run it once whenever you want to add new channels to JARVIS.

```bash
# 1. Edit the channels list inside RSSextractor.py
# 2. Run:
python RSSextractor.py
# 3. Copy the printed UC... IDs into memory.json → youtube_channels
```

Full guide → [docs/YOUTUBE_SUBSCRIPTIONS.md](docs/YOUTUBE_SUBSCRIPTIONS.md)

### `whatsapp_listener.py` — WhatsApp Notification Listener
Reads real Windows toast notifications from WhatsApp Desktop and Chrome (WhatsApp Web) using the Windows Runtime API (`winrt`). Runs as a background daemon thread inside JARVIS — no manual start needed. Detects incoming messages, reads sender + content, generates AI reply suggestions via Groq, and triggers JARVIS's reply confirmation system.

Requires Windows notification access:  
`Settings → System → Notifications → Notification access` → enable for Python/JARVIS

---

## FRIDAY / Vision

FRIDAY is JARVIS's screen automation agent. Prefix any command with `friday` to activate it.

```
INPUT > friday open word and type hello world
INPUT > friday close the spotify tab
INPUT > friday what's on screen
INPUT > friday open youtube and search lofi music
```

FRIDAY captures your screen every second, uses the Groq vision model to understand what it sees, and executes precise DPI-aware mouse and keyboard actions. It uses the same JarvisHUD and voice as JARVIS — no second window.

Requires `GROQ_API_KEY` in `.env`. Full guide → [docs/VISION.md](docs/VISION.md)

---

## Configuration

### Behavior Baselines (`memory.json`)

```json
{
  "base_start_time": "14:00",
  "base_sleep_time": "00:00"
}
```

Set these to your actual daily schedule so JARVIS knows when you're early, on time, or late.

### YouTube Channels (`memory.json`)

```bash
python RSSextractor.py    # prints UC... IDs for any YouTube URL you provide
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
pip install pandas matplotlib scikit-learn openpyxl   # data analysis
pip install SpeechRecognition PyAudio                  # voice input
ollama run tinyllama                                   # local AI fallback
```

---

## Privacy

All data stays local. Nothing is transmitted except query text to your configured API endpoints.

| Data | Stored in | Sent? |
|------|-----------|-------|
| Commands & usage | `memory.json` | Never |
| Logs | `logs.json` | Never |
| Routines | `routines.json` | Never |
| API keys | `.env` | Only to the configured endpoint |
| Query text | — | Only when querying Serper / Groq / xAI |

---

## Documentation

| File | Topic |
|------|-------|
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
| [docs/VISION.md](docs/VISION.md) | FRIDAY screen automation agent |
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
