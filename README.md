# J.A.R.V.I.S. — Hybrid AI Assistant

> **J**ust **A** **R**ather **V**ersatile **I**nterface **S**ystem  
> Fast, intelligent Windows assistant combining instant command execution with AI-powered automation.

---

## 🚀 Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env  # Add your API keys
python jarvis.py      # Run with voice
```

---

## ✨ Features

### 🎯 [Query Automation](docs/QUERY_AUTOMATION.md)
AI answers + automatic platform opening for information queries.

```bash
> bengal elections 2026
JARVIS: [AI provides summary]
        Opened Google News and YouTube, Boss.
```

### 🎵 [Media & App Controls](docs/MEDIA_CONTROLS.md)
```bash
> play lofi hip hop
> open vscode
> pause
```

### 📁 [File & Folder Opening](docs/FILE_OPENER.md)
```bash
> open jarvis.py
> open downloads
> open d drive
```

### 🔄 [Routines](docs/ROUTINES.md)
```bash
> set routine work mode
  Step 1 > open brave
  Step 2 > play lofi
  Step 3 > done
> activate work mode
```

### ⏰ [Scheduling](docs/SCHEDULING.md)
```bash
> schedule play lofi everyday at 21:00
> schedule activate work mode weekdays at 9:00
```

### 📊 [Behavior Tracking](docs/BEHAVIOR_TRACKING.md)
```bash
[14:12] JARVIS: You are 12 minutes late today, Boss.
> play blinding lights
JARVIS: Playing your favourite, 'Blinding Lights'.
```

---

## ⚙️ Configuration

### API Keys (`.env`)

```bash
# Required: AI for intent routing
XAI_API_KEY=your_key_here  # Groq (gsk_...) or xAI (xai-...)

# Recommended: Web search
SERPER_API_KEY=your_key_here  # serper.dev (2,500 free/month)

# Optional: News fallback
NEWS_API_KEY=your_key_here  # newsapi.org
```

### Optional: Local AI
```bash
ollama run tinyllama  # Offline fallback
```

---

## 📚 Documentation

- **[Query Automation](docs/QUERY_AUTOMATION.md)** — Automatic platform opening
- **[Media Controls](docs/MEDIA_CONTROLS.md)** — Play music, open apps
- **[File Opener](docs/FILE_OPENER.md)** — Open files and folders
- **[Routines](docs/ROUTINES.md)** — Automate command sequences
- **[Scheduling](docs/SCHEDULING.md)** — Schedule commands
- **[Behavior Tracking](docs/BEHAVIOR_TRACKING.md)** — Habit learning
- **[Architecture](docs/ARCHITECTURE.md)** — System design
- **[Examples](docs/EXAMPLES.md)** — Real-world usage
- **[Index](docs/INDEX.md)** — Complete documentation

---

## 🎯 Common Commands

```bash
# Media
play <song>                    # Play on YouTube/Spotify
pause / resume                 # Control playback

# Apps & Files
open <app/url>                 # Launch app or website
open <file>                    # Open file or folder
open <name> app                # Force app (skip file search)
close <app>                    # Terminate app

# Routines
set routine <name>             # Create routine
activate <name>                # Execute routine

# Scheduling
schedule <cmd> <day> <time>    # Schedule task
list scheduled                 # Show tasks

# System
voice                          # Voice input
exit / quit                    # Shutdown
```

---

## 🎤 Voice I/O

**Input:** Type `voice` or press `Ctrl+L`  
**Output:** All responses spoken automatically (disable with `--no-voice`)

---

## 🔒 Privacy

- ✅ Manual commands processed locally
- ✅ All data stored locally (`memory.json`, `routines.json`)
- ✅ API keys in `.env` (never transmitted)

---

## 📦 Requirements

- **OS:** Windows 10/11
- **Python:** 3.8+
- **Dependencies:** See `requirements.txt`

---

## 🙏 Acknowledgments

- **Grok (xAI) / Groq** — AI intent routing
- **Ollama** — Local AI fallback
- **Serper** — Real-time web search

---

**Made with ❤️ for productivity and automation**
