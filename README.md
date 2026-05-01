# J.A.R.V.I.S. — Hybrid AI Assistant

> **J**ust **A** **R**ather **V**ersatile **I**nterface **S**ystem  
> A fast, intelligent Windows assistant combining instant command execution with AI-powered automation.

---

## 🚀 Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Setup environment
cp .env.example .env
# Add your API keys (see Configuration below)

# 3. Run
python jarvis.py                              # Interactive with voice
python jarvis.py --no-voice                   # Interactive silent
python jarvis.py --run "play lofi hip hop"    # Headless mode
```

---

## ✨ Key Features

### 🎯 [Query Automation](docs/QUERY_AUTOMATION.md)
Provides AI answers AND opens relevant platforms — best of both worlds!

```bash
> bengal elections 2026
JARVIS: Let me answer that for you, Boss...
        [AI provides summary of Bengal elections 2026]
        Searching for news: 'bengal elections 2026'
        Opened Google News and YouTube, Boss.

> petrol pumps near gota
JARVIS: Let me answer that for you, Boss...
        [AI provides information about petrol pumps in Gota]
        Finding locations: 'petrol pumps near gota'
        Opened Google Maps and today's petrol prices, Boss.
```

**How it works:** 
1. Provides AI-generated answer immediately
2. Opens 1-2 relevant platforms for further exploration
3. **Default browser:** Chrome (unless you specify "brave" in your query)

---

### 🎵 [Media & App Controls](docs/MEDIA_CONTROLS.md)
Play music, open apps, control playback — all with natural commands.

```bash
> play lofi hip hop
> open vscode
> pause
> close chrome
```

**Smart features:** Tab reuse, browser memory, 55+ pre-mapped web apps.

---

### 🔄 [Routines](docs/ROUTINES.md)
Automate command sequences with named routines.

```bash
> set routine work mode
  Step 1 > open brave
  Step 2 > play lofi hip hop
  Step 3 > open vscode
  Step 4 > done

> activate work mode
```

**Powerful:** Chain any commands, edit steps, integrate with scheduling.

---

### ⏰ [Scheduling](docs/SCHEDULING.md)
Schedule commands to run automatically using Windows Task Scheduler.

```bash
> schedule play lofi everyday at 21:00
> schedule activate work mode weekdays at 9:00
> schedule youtube saturday 12:15
```

**Flexible:** Task, day, and time can be in any order. JARVIS doesn't need to stay running.

---

### 📊 [Behavior Tracking](docs/BEHAVIOR_TRACKING.md)
JARVIS learns your patterns and provides contextual responses.

```bash
[14:12] JARVIS: You are 12 minutes late today, Boss.

> play blinding lights
JARVIS: Playing your favourite, 'Blinding Lights'. Good choice, Boss.
```

**Tracks:** Daily times, music preferences, browser/app usage, command patterns.

---

## 🏗️ Architecture

**Four-layer execution:**

1. **Manual commands** — Instant execution (play, open, close, pause, etc.)
2. **Query automation** — Intelligent platform selection for information queries
3. **Cloud AI** — Grok/Groq for intent routing and chat
4. **Local fallback** — Ollama TinyLlama when offline or rate-limited

```
User Input
    ↓
Manual Check → Execute instantly
    ↓ [if not manual]
AI Routing → Classify intent
    ↓
├─ Command → Execute internally
├─ Query → Open relevant platforms
└─ Chat → Generate response
```

See [Architecture Details](docs/ARCHITECTURE.md) for complete system design.

---

## ⚙️ Configuration

### API Keys (`.env`)

```bash
# Required: AI for intent routing and chat
XAI_API_KEY=your_key_here
# Get from: console.groq.com (Groq) or x.ai (xAI)
# Supports both: gsk_... (Groq) or xai-... (xAI)

# Recommended: Real-time web search
SERPER_API_KEY=your_key_here
# Get from: serper.dev (2,500 free searches/month)

# Optional: News fallback
NEWS_API_KEY=your_key_here
# Get from: newsapi.org
```

### Optional: Local AI Fallback

```bash
# Install Ollama from https://ollama.com
ollama run tinyllama
```

**Benefits:** Works offline, no rate limits, privacy-focused.

---

## 📚 Documentation

### Feature Guides
- **[Query Automation](docs/QUERY_AUTOMATION.md)** — Automatic platform opening for queries
- **[Media Controls](docs/MEDIA_CONTROLS.md)** — Play music, open apps, control playback
- **[Routines](docs/ROUTINES.md)** — Automate command sequences
- **[Scheduling](docs/SCHEDULING.md)** — Schedule commands with Windows Task Scheduler
- **[Behavior Tracking](docs/BEHAVIOR_TRACKING.md)** — Habit learning and contextual responses

### Technical Docs
- **[Architecture](docs/ARCHITECTURE.md)** — System design and data flow
- **[Examples](docs/EXAMPLES.md)** — Real-world usage scenarios
- **[Documentation Index](docs/INDEX.md)** — Complete documentation guide
- **[Implementation](docs/IMPLEMENTATION.md)** — Technical implementation details

---

## 🎯 Common Commands

### Media
```bash
play <song>                    # Play on YouTube/Spotify
pause / resume                 # Control playback
next / previous                # Track navigation
```

### Apps
```bash
open <app/url>                 # Launch app or website
go to <app>                    # Focus existing window
close <app>                    # Terminate app
close tab                      # Close browser tab
```

### Routines
```bash
set routine <name>             # Create routine
activate <name>                # Execute routine
list routines                  # Show all routines
```

### Scheduling
```bash
schedule <cmd> <day> <time>    # Schedule task (flexible order)
list scheduled                 # Show scheduled tasks
delete scheduled <name>        # Delete task
```

### System
```bash
what time is it                # Current time
weather in <city>              # Live weather
voice                          # Voice input
exit / quit                    # Shutdown
```

---

## 🎤 Voice I/O

**Input:** Type `voice` or press `Ctrl+L` → speak → text shown before execution

**Output:** All responses spoken automatically (disable with `--no-voice`)

**Requirements:**
```bash
pip install SpeechRecognition PyAudio pyttsx3
```

---

## 🔒 Privacy

- ✅ Manual commands processed locally (no external calls)
- ✅ AI only called for non-command queries
- ✅ Voice input requires explicit trigger
- ✅ All data stored locally (`memory.json`, `routines.json`, `logs.json`)
- ✅ API keys stored in `.env` (never logged or transmitted)

---

## 🛠️ Extending JARVIS

### Add Manual Command
1. Add keyword to `ActionExecutor.MANUAL_KEYWORDS`
2. Add handler in `ActionExecutor.execute_manual()`
3. Add logic in `SystemActions`

### Add Web App Shortcut
```python
# In SystemActions.WEB_APPS
"myapp": "https://myapp.com"
```

### Add AI Intent
Update `IntentRouter.route()` prompt, handle in `ActionExecutor.execute()`

---

## 📦 Requirements

- **OS:** Windows 10/11
- **Python:** 3.8+
- **Dependencies:** See `requirements.txt`

```bash
pip install pywin32 psutil pyautogui requests youtube-search-python python-dotenv pyttsx3 beautifulsoup4
```

---

## 🤝 Contributing

Contributions welcome! Please:
1. Read the [Architecture](docs/ARCHITECTURE.md) docs
2. Follow existing code style
3. Add tests for new features
4. Update documentation

---

## 📄 License

MIT License — See `LICENSE` file for details.

---

## 🙏 Acknowledgments

- **Grok (xAI)** / **Groq** — AI intent routing
- **Ollama** — Local AI fallback
- **Serper** — Real-time web search
- **Windows Task Scheduler** — Scheduling integration

---

## 📞 Support

- **Issues:** [GitHub Issues](https://github.com/yourusername/jarvis/issues)
- **Docs:** See `docs/` folder
- **Examples:** See [docs/EXAMPLES.md](docs/EXAMPLES.md)

---

**Made with ❤️ for productivity and automation**
