# J.A.R.V.I.S. — Hybrid AI Assistant

> **J**ust **A** **R**ather **V**ersatile **I**nterface **S**ystem  
> Fast, intelligent Windows assistant combining instant command execution with AI-powered automation.

---

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env   # add your API keys
python jarvis.py
```

---

## Features

### 🎵 Media & App Controls — [docs](docs/MEDIA_CONTROLS.md)

Play music, open/close apps and websites, control playback. Smart tab reuse — music plays in the background automatically.

```
> play halka halka
JARVIS: Playing your favourite, 'halka halka'. Good choice, Boss.

> play lofi on brave
JARVIS: Playing 'lofi', Boss.

> open kiro
JARVIS: Opening Kiro locally, Boss.

> open instagram
JARVIS: Opening Instagram, Boss.

> close youtube
JARVIS: Closing YouTube, Boss.

> pause / resume / next / previous
```

---

### 📁 File & Folder Opening — [docs](docs/FILE_OPENER.md)

Open any file or folder using natural language. Searches your entire system — Desktop, Documents, Downloads, all drives. Fuzzy matching, extension hints, recency priority.

```
> open jarvis.py
JARVIS: Found jarvis.py in ~/Desktop. Opening now, Boss.

> open resume pdf
JARVIS: Found resume.pdf in ~/Documents. Opening now, Boss.

> open downloads
JARVIS: Opening folder: Downloads, Boss.

> open d drive
JARVIS: Opening folder: D:\, Boss.
```

---

### 🔍 Query Automation — [docs](docs/QUERY_AUTOMATION.md)

AI answers + automatic platform opening. 4 intent types × 10 domains. Live data always fetched for real-time queries — never AI guessing.

```
> ipl score today
JARVIS: GT are currently 145/3 in 16 overs against PBKS.
[Google Sports + CREX open automatically]

> weather in ahmedabad
JARVIS: Hot and sunny, 38°C. Feels like 41°C.
[Google opens automatically]

> petrol pumps near gota
JARVIS: [nearest pumps with distances]
[Google Maps opens automatically]

> what is black hole
JARVIS: [explanation]
[Google + YouTube open automatically]

> capital of france
JARVIS: Paris.
[no browser — factual answer inline]
```

---

### 🌐 Translation — [docs](docs/TRANSLATION.md)

Translate between 60+ languages. Auto-detects source language. No API key required.

```
> translate hola
JARVIS: "hola" in English is "hello"

> translate hello to hindi
JARVIS: "hello" in Hindi is "नमस्ते"

> translate नमस्ते to french
JARVIS: "नमस्ते" in French is "Bonjour"

> translate good morning to japanese
JARVIS: "good morning" in Japanese is "おはようございます"
```

---

### 📊 Data Analysis — [docs](docs/DATA_ANALYSIS.md)

Load CSV or Excel files from anywhere on your system, get stats, generate a trend chart, and predict the next value using linear regression.

```
> analyze sales.csv
JARVIS: Dataset: 120 rows, 5 columns.
JARVIS: Revenue: avg=45000.0, max=90000, min=10000
JARVIS: Chart saved: chart.png
JARVIS: Predicted next Revenue: 47250.0
[chart.png opens automatically]
```

Requires: `pip install pandas matplotlib scikit-learn openpyxl`

---

### 💬 WhatsApp Messaging — [docs](docs/REPLY_SYSTEM.md)

**Send messages** via natural language. Contact verified before sending — never misfires.

```
> reply to adish on whatsapp that laale aaja niche FF khelne
JARVIS: Message sent to Adish, Boss.

> reply to mishwa that hi this is JARVIS
JARVIS: Message sent to Mishwa, Boss.
```

**Incoming message intelligence** — JARVIS monitors WhatsApp Web in the background every 10 seconds. When new messages arrive, it notifies you and suggests an AI-generated reply. Nothing is ever sent without your explicit confirmation.

```
[Background — JARVIS detects unread messages]
JARVIS: Adish sent 3 new messages.
JARVIS: Suggested reply to Adish: "bhai aa ja 😂" — say 'send it' to confirm.

> send it
JARVIS: Message sent, Boss.

> cancel
JARVIS: Reply cancelled, Boss.
```

Suggestions expire after 60 seconds. Only one pending reply at a time. Personalised quick replies for known contacts (no AI call needed).

---

### 🔄 Routines — [docs](docs/ROUTINES.md)

Named command sequences. Create, edit, and execute multi-step workflows with a single command.

```
> set routine work mode
  Step 1 > open brave
  Step 2 > play lofi hip hop
  Step 3 > open kiro
  Step 4 > done
JARVIS: Routine 'Work Mode' created with 3 steps, Boss.

> activate work mode
JARVIS: Routine completed, Boss.

> add "open discord" to routine work mode
> remove "lofi" from routine work mode
> delete routine work mode
```

---

### ⏰ Scheduling — [docs](docs/SCHEDULING.md)

Schedule any command using Windows Task Scheduler. JARVIS doesn't need to stay running — Windows handles execution.

```
> schedule play lofi everyday at 21:00
JARVIS: Scheduled daily at 21:00, Boss.

> schedule activate work mode weekdays at 9:00
JARVIS: Scheduled for weekdays at 09:00, Boss.

> schedule open youtube saturday at 12:15
> list scheduled
> delete scheduled play lofi
```

---

### 🌅 Daily Briefing — [docs](docs/DAILY_BRIEFING.md)

Automatic morning briefing on the first launch of each day. Skipped on subsequent launches.

```
JARVIS: Good to see you, Sir. Here's your daily briefing.
JARVIS: Hot and sunny in Ahmedabad, 38°C. Feels like 41°C.
JARVIS: Here are the latest updates: India's GDP growth...
JARVIS: Trending right now: IPL 2026 playoffs, Budget 2026...
```

---

### 📺 YouTube Subscription Updates — [docs](docs/YOUTUBE_SUBSCRIPTIONS.md)

New video alerts from your subscribed channels on first launch. Say `play it` to open the first one immediately.

```
JARVIS: Checking your YouTube subscriptions...
JARVIS: You have 2 new videos from your subscriptions.
JARVIS: TechBurner uploaded: iPhone 16 Pro Max Review!
JARVIS: Technogamerz uploaded: GTA 6 Gameplay - First Look
JARVIS: Say 'play it' to watch the first one, Boss.

> play it
JARVIS: Opening 'iPhone 16 Pro Max Review!' by TechBurner, Boss.
```

Requires `YOUTUBE_API_KEY` in `.env` and channel IDs in `memory.json → youtube_channels`.

---

### 🧠 Behavior Tracking — [docs](docs/BEHAVIOR_TRACKING.md)

Learns your patterns. Tracks start/end times, music preferences, browser and app usage. Gives contextual responses based on your habits.

```
[First launch]
JARVIS: You are 12 minutes late today, Boss. Noted.
JARVIS: For context — you primarily use Brave,
        'halka halka' is your most played track.

[Logout]
> goodnight jarvis
JARVIS: You are 47 minutes late for sleep, Boss. Don't make a habit of it.
```

---

### 💡 Suggestion Engine — [docs](docs/SUGGESTION_ENGINE.md)

One smart, context-aware suggestion after every command. Domain-aware for queries — sports, weather, finance, news, movies.

```
> open whatsapp
JARVIS: You usually follow this with 'open instagram'.

> which ipl match today
JARVIS: MI vs LSG at 7:30 PM IST.
JARVIS: You may want to check live score.

> weather in ahmedabad
JARVIS: Hot and sunny, 38°C.
JARVIS: You may want to check weekly forecast.

> bitcoin price today
JARVIS: Bitcoin at $62,450 USD.
JARVIS: You may want to view detailed chart.

> translate hola
JARVIS: "hola" in English is "hello"
[no suggestion — translate has no relevant follow-up]
```

---

### 🎤 Voice I/O — [docs](docs/VOICE_AND_RATE_LIMITING.md)

Speak commands or mute/unmute voice output at any time. All responses spoken automatically via Windows SAPI.

```
> voice          # or press Ctrl+L to listen
> mute           # stop voice output instantly
> unmute         # restore voice output
```

Disable permanently with `--no-voice` flag.

---

## All Commands

```
# Media
play <song>                              Play on YouTube (default)
play <song> on spotify                   Play on Spotify
play <song> on brave                     Play in Brave browser
pause / resume / next / previous / skip  Playback controls

# Apps & Websites
open <app>                         Launch local app
open <url>                         Open URL directly
open <app> on chrome               Force browser
close <app>                        Terminate app
close <website>                    Close browser tab
close tab                          Close current tab
go to <app>                        Focus existing window

# Files & Folders
open <filename>                    Open file (fuzzy match, searches whole system)
open <folder>                      Open folder
open <x> drive                     Open drive root

# Translation
translate <text>                   Translate to English
translate <text> to <language>     Translate to any language

# Data Analysis
analyze <file.csv>                 Analyze CSV file
analyze <file.xlsx>                Analyze Excel file

# WhatsApp — Send
reply to <name> on whatsapp that <msg>
reply to <name> that <msg>
send message to <name> on whatsapp that <msg>

# WhatsApp — Reply confirmation (after JARVIS detects incoming message)
send it / send reply / yes send    Confirm and send suggested reply
cancel / don't send / discard      Discard suggested reply

# Volume
increase volume <n>                Increase by n%
decrease volume <n>                Decrease by n%
set volume <n>                     Set to n%
mute / unmute                      Voice output on/off

# Routines
set routine <name>                 Create routine (interactive)
activate <name>                    Execute routine
list routines                      Show all routines
delete routine <name>              Delete routine
add "<cmd>" to routine <name>      Add step
remove "<text>" from routine <name> Remove step (fuzzy match)
update "<old>" to "<new>" in routine <name>

# Scheduling
schedule <cmd> [day] [time]        Schedule task (flexible word order)
list scheduled                     Show scheduled tasks
delete scheduled <name>            Delete task

# Voice
voice                              Speak a command (or press Ctrl+L)

# YouTube subscriptions
play it                            Open the first announced subscription video

# System
exit / quit                        Shutdown JARVIS
goodnight jarvis                   Log out for the day
```

---

## Configuration

### API Keys (`.env`)

```bash
# Required — AI intent routing, briefing, suggestions
XAI_API_KEY=your_key_here     # Groq key (gsk_...) or xAI key (xai-...)

# Recommended — real-time search, query answers, daily briefing
SERPER_API_KEY=your_key_here  # serper.dev — 2,500 free searches/month

# Optional — news headlines fallback
NEWS_API_KEY=your_key_here    # newsapi.org

# Optional — YouTube subscription updates
YOUTUBE_API_KEY=your_key_here # console.cloud.google.com → YouTube Data API v3
```

**Key detection is automatic.** A `gsk_` prefix uses Groq (`llama-3.3-70b-versatile`). Anything else uses xAI Grok (`grok-beta`).

### Optional: Local AI Fallback

```bash
ollama run tinyllama   # used when Groq/Grok rate limit is hit
```

### Behavior Baselines (`memory.json`)

```json
{
  "base_start_time": "14:00",
  "base_sleep_time": "00:00"
}
```

Adjust to your actual schedule for accurate early/late feedback.

### YouTube Channels (`memory.json`)

```json
{
  "youtube_channels": [
    "UCo8bcnLyZH8tBIH9V1mLgqQ",
    "UCldiyVKQMpFBMiMkMEYFnEg"
  ]
}
```

Find a channel ID by viewing the YouTube channel page source and searching for `"channelId"`.

---

## Requirements

**OS:** Windows 10/11  
**Python:** 3.8+

### Install

```bash
# Core dependencies
pip install -r requirements.txt

# Data analysis (optional)
pip install pandas matplotlib scikit-learn openpyxl

# Voice input (optional)
pip install SpeechRecognition PyAudio
```

### Core Libraries

| Library | Purpose |
|---------|---------|
| `pyautogui` | Keyboard/mouse automation |
| `pyperclip` | Clipboard operations |
| `psutil` | Process management |
| `pywin32` | Windows API (win32gui, win32process) |
| `requests` | HTTP calls to APIs |
| `python-dotenv` | `.env` file loading |
| `difflib` | Fuzzy matching (stdlib) |

---

## Privacy

| Data | Where stored | Transmitted? |
|------|-------------|--------------|
| Commands | `memory.json` (local) | Never |
| Song/app/browser usage | `memory.json` (local) | Never |
| Logs | `logs.json` (local) | Never |
| Routines | `routines.json` (local) | Never |
| API keys | `.env` (local) | Only to configured API endpoint |
| Query text | Sent to Serper/Groq/xAI | Only when querying |

Manual commands (play, open, close, volume, routines, scheduling) are processed entirely locally — no API call made.

---

## Documentation

| Doc | Topic |
|-----|-------|
| [docs/INDEX.md](docs/INDEX.md) | Full documentation index |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design and data flows |
| [docs/MEDIA_CONTROLS.md](docs/MEDIA_CONTROLS.md) | Media and app commands |
| [docs/FILE_OPENER.md](docs/FILE_OPENER.md) | File and folder opening |
| [docs/QUERY_AUTOMATION.md](docs/QUERY_AUTOMATION.md) | Intent-based search automation |
| [docs/TRANSLATION.md](docs/TRANSLATION.md) | Multi-language translation |
| [docs/DATA_ANALYSIS.md](docs/DATA_ANALYSIS.md) | CSV/Excel analysis |
| [docs/REPLY_SYSTEM.md](docs/REPLY_SYSTEM.md) | WhatsApp send + intelligence |
| [docs/ROUTINES.md](docs/ROUTINES.md) | Command sequences |
| [docs/SCHEDULING.md](docs/SCHEDULING.md) | Task scheduling |
| [docs/DAILY_BRIEFING.md](docs/DAILY_BRIEFING.md) | Morning briefing |
| [docs/YOUTUBE_SUBSCRIPTIONS.md](docs/YOUTUBE_SUBSCRIPTIONS.md) | YouTube subscription updates |
| [docs/BEHAVIOR_TRACKING.md](docs/BEHAVIOR_TRACKING.md) | Habit tracking |
| [docs/SUGGESTION_ENGINE.md](docs/SUGGESTION_ENGINE.md) | Post-execution suggestions |
| [docs/VOICE_AND_RATE_LIMITING.md](docs/VOICE_AND_RATE_LIMITING.md) | Voice I/O and rate limits |
| [docs/COMMAND_PRIORITY.md](docs/COMMAND_PRIORITY.md) | Command routing priority |
| [docs/EXAMPLES.md](docs/EXAMPLES.md) | Real-world examples |
| [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md) | Technical details |

---

## Acknowledgments

- **Groq / xAI** — AI intent routing and response generation
- **Google Translate** — Free translation endpoint (no key needed)
- **Serper** — Real-time Google search API
- **NewsAPI** — News headlines fallback
- **YouTube Data API v3** — Subscription video updates
- **Ollama / TinyLlama** — Local AI fallback
- **Windows SAPI** — Built-in text-to-speech

---

**Made with ❤️ for productivity and automation**

---

## 📬 Contact

If you run into any bugs, difficulties, or have suggestions for new features, feel free to reach out:

**Gmail:** [techcoddy@gmail.com](mailto:techcoddy@gmail.com)
