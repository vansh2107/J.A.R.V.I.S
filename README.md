# J.A.R.V.I.S. Hybrid AI Engine

> Just A Rather Versatile Interface System — a fast, reliable Windows assistant combining instant command execution with cloud and local AI.

**Three-layer execution:**
1. **Instant manual rules** — play, open, close, media, routines, scheduling (zero latency, zero API cost)
2. **Cloud AI** — Grok (xAI) or Groq (Llama-3.3-70B) for intent routing and chat
3. **Local AI fallback** — Ollama TinyLlama when rate limits hit or offline

---

## Quick Start

```bash
# 1. Install dependencies
pip install pywin32 psutil pyautogui requests SpeechRecognition PyAudio youtube-search-python python-dotenv pyttsx3 beautifulsoup4

# 2. Setup environment
cp .env.example .env
# Edit .env with your API keys (see below)

# 3. Optional: Install Ollama for local AI fallback
# Download from https://ollama.com, then:
ollama run tinyllama

# 4. Run
python jarvis.py                              # Interactive with voice
python jarvis.py --no-voice                   # Interactive silent
python jarvis.py --run "play lofi hip hop"    # Headless (scheduled tasks)
```

**API Keys** (add to `.env`):
- **XAI_API_KEY** (required): [console.groq.com](https://console.groq.com) or [x.ai](https://x.ai) — supports both Groq (`gsk_...`) and xAI (`xai-...`) keys
- **SERPER_API_KEY** (recommended): [serper.dev](https://serper.dev) — 2,500 free searches/month for real-time Google search
- **NEWS_API_KEY** (optional): [newsapi.org](https://newsapi.org) — fallback for news queries

---

## Commands

### Media & Apps

| Command | Action |
|---|---|
| `play <song>` | Play on YouTube (default) / `on spotify` / `on brave` |
| `pause` / `resume` | Control playback (OS media keys, auto-fallback) |
| `next` / `skip` / `previous` | Track navigation |
| `open <app/url>` | Launch app or website (smart resolution: local → URL → map → domain guess) |
| `go to <app>` | Focus existing window (no relaunch) |
| `close <app>` | Terminate app process |
| `close <website>` | Close browser tab (tries tab first, then app) |
| `close tab` | Close current tab (Ctrl+W) |
| `close this app` | Terminate focused window |
| `open it again` | Reopen last app from memory |

**Opening:** Resolves local installs, direct URLs (`github.com/user`, `https://...`), 55+ pre-mapped web apps, domain guesses (`<target>.com`), or Google search (last resort).

**Closing:** Intelligently closes browser tabs (searches window titles, sends Ctrl+W) or terminates apps. Supports Chrome, Brave, Edge, Firefox, Opera.

### Routines

| Command | Action |
|---|---|
| `set routine <name>` | Create multi-step routine (interactive) |
| `activate <name>` | Execute saved routine |
| `list routines` | Show all routines |
| `delete routine <name>` | Delete routine |
| `remove "<text>" from routine <name>` | Remove step (fuzzy match, 40% threshold) |
| `update "<old>" to "<new>" in routine <name>` | Update step (fuzzy match) |
| `add "<text>" to routine <name>` | Add new step |

**Example:**
```
> set routine work mode
  Step 1 > open brave
  Step 2 > play lofi hip hop
  Step 3 > open vscode
  Step 4 > done

> activate work mode          # Executes all steps sequentially
> remove "lofi" from routine work mode    # Fuzzy matches "play lofi hip hop"
> update "brave" to "chrome" in routine work mode
> add "open discord" to routine work mode
```

Steps can be any JARVIS command (manual or AI). Failed steps are skipped. Recursive `activate` blocked. Stored in `routines.json`.

### Scheduling

| Command | Action |
|---|---|
| `schedule <cmd> at <time>` | One-time task |
| `schedule <cmd> everyday/daily at <time>` | Daily task |
| `schedule <cmd> weekdays/weekends at <time>` | Weekly task |
| `schedule <cmd> monday at <time>` | Specific day (mon–sun) |
| `list scheduled` | Show all JARVIS tasks |
| `delete scheduled <name>` | Delete task |

Uses **Windows Task Scheduler** (`schtasks`) — JARVIS doesn't need to stay running. At trigger time, Windows runs `python jarvis.py --run "<cmd>"`.

**Time formats:** `21:00`, `9:00 PM`, `9 PM`, `9:30pm`

**Examples:**
```
> schedule play lofi everyday at 21:00
> schedule open vscode weekdays at 9:00
> schedule activate work mode monday at 8:30
> delete scheduled play lofi
```

### Behavior & Habit Tracking

JARVIS learns your patterns and provides contextual responses.

**Tracked data:**
- Daily start/end times (compares to baselines: `base_start_time` 14:00, `base_sleep_time` 00:00)
- Music preferences (play counts)
- Browser/app usage (frequency)
- Command frequency

**Examples:**
```
[STARTUP 14:12] → "You are 12 minutes late today, Sir."
[LOGOUT] > goodnight jarvis → "You are 47 minutes late for sleep, Sir."
> play blinding lights → "Playing your favourite, 'Blinding Lights'."
> open chrome → "Opening Chrome — your preferred browser, Sir."
```

**Logout phrases:** `goodnight jarvis`, `logging out for the day`, `shutting down for the day`, `see you tomorrow`

Baselines configurable in `memory.json`.

### Real-Time Web Search

JARVIS searches Google in real-time using Serper API and provides AI-powered answers.

**Triggers:** `news`, `latest`, `current`, `what's going on`, `tell me about`, `search`, `find`

**Flow:** Detect search → Google (Serper) → Extract context → AI summarization → Response

**Fallback chain:** Serper API → NewsAPI → General AI

**Examples:**
```
> what's going on in bengal elections 2026
> latest news about AI developments
> current situation in tech industry
> tell me about quantum computing
```

**Setup:** Get free key from [serper.dev](https://serper.dev) (2,500/month), add to `.env`: `SERPER_API_KEY=your_key`

### System Info

| Command | Action |
|---|---|
| `what time is it` | Current time (IST) |
| `what's the date` | Current date |
| `weather in <city>` | Live weather via wttr.in |
| `hi` / `hello` / `hey` | Greeting (instant, no AI) |
| `exit` / `quit` | Shutdown |

---

## Voice I/O

**Input:** Type `voice` or press `Ctrl+L` → microphone activates → text shown before execution

**Output:** All responses spoken via `pyttsx3` (background daemon thread, non-blocking). Responses >400 chars truncated. ANSI codes stripped. Disable with `--no-voice` or at runtime. Headless mode (`--run`) always silent.

---

## Architecture

```
JarvisEngine.handle_command()
    │
    ├─ Routine cmds (set/activate/list/delete) → RoutineEngine → routines.json
    ├─ Scheduler cmds (schedule/delete/list) → SchedulerEngine → schtasks
    ├─ Manual keywords (play/open/close/pause/next/...) → ActionExecutor.execute_manual()
    │   ├─ SystemActions (open/close/media keys/weather/time)
    │   └─ MediaSearcher (YouTube/Spotify search + tab reuse)
    │
    └─ Everything else → IntentRouter (AI)
        ├─ Cloud: Grok/Groq (with RateLimiter)
        └─ Fallback: Ollama TinyLlama
            └─ ActionExecutor.execute() or ChatManager
```

**Key Classes:**

| Class | Responsibility |
|---|---|
| `JarvisEngine` | Main loop, command routing, intercept blocks |
| `RoutineEngine` | Create/persist/execute/delete routines |
| `SchedulerEngine` | Windows Task Scheduler integration (`schtasks`) |
| `ActionExecutor` | Maps commands to system actions |
| `SystemActions` | OS-level ops (open/close/focus/media/weather) |
| `MediaSearcher` | YouTube search, Spotify URI, smart tab reuse |
| `IntentRouter` | AI intent parsing (Grok/Groq + Ollama fallback) |
| `ChatManager` | Conversational responses, fast-path greetings |
| `SearchManager` | Real-time web search (Serper/NewsAPI) |
| `BehaviorTracker` | Habit tracking, contextual responses |
| `VoiceManager` | Speech-to-text (Google Speech Recognition) |
| `VoiceOutput` | Text-to-speech (pyttsx3, daemon thread) |
| `JarvisMemory` | Persistent state (last app/song/browser, behavior data) |
| `RateLimiter` | Tracks Groq free-tier limits (RPM/RPD/TPM/TPD) |

---

## Technical Details

**Media Controls:** OS-level SMTC keys (`playpause`, `nexttrack`, `prevtrack`) work in background. Auto-fallback: if no window title change after 0.5s, focuses media window and sends shortcuts (`k`/`l`/`j` for YouTube, media keys for Spotify).

**Close App:** Finds processes via `psutil`, terminates gracefully (3s timeout → escalates to kill). Protected: `explorer.exe`, `winlogon.exe`, `csrss.exe`, `lsass.exe`, `services.exe`, `smss.exe`, `wininit.exe`.

**Close Tab:** Searches browser windows for matching title, focuses window, sends `Ctrl+W`. Supports Chrome, Brave, Edge, Firefox, Opera. URL cleaning (removes `https://`, `www.`, trailing slashes). Case-insensitive fuzzy matching.

**Rate Limiting:** Groq free-tier: 30 RPM, 12K TPM, 1K RPD, 100K TPD. Auto-switches to Ollama before hitting caps.

**Persistent Files:**

| File | Contents | Committed? |
|---|---|---|
| `.env` | API keys (XAI_API_KEY, SERPER_API_KEY, NEWS_API_KEY) | ❌ |
| `memory.json` | Last app/song/browser, API counters, behavior data | ❌ |
| `routines.json` | Named routines with steps/delays | ❌ |
| `logs.json` | Last 100 action logs with timestamps | ❌ |

---

## Extending JARVIS

**Add manual command:**
1. Add keyword to `ActionExecutor.MANUAL_KEYWORDS`
2. Add handler in `ActionExecutor.execute_manual()`
3. Add OS logic as `@staticmethod` in `SystemActions`

**Add web app shortcut:** Add to `SystemActions.WEB_APPS`:
```python
"notion": "https://www.notion.so",
```

**Add AI intent:** Update `IntentRouter.route()` prompt, handle in `ActionExecutor.execute()`

**Add scheduled task programmatically:**
```python
SchedulerEngine.schedule("my task", "22:00", "play jazz")
```

---

## Terminal UI

- **Blue** — recognized commands | **Magenta** — chat/unknown | **Orange** — exit/quit
- Animated `Thinking...` spinner during AI calls
- `ESC` — clear input | `Ctrl+L` — voice input | `Ctrl+C` — graceful shutdown

---

## Privacy

- Manual commands processed locally — no external calls
- AI only called for non-command queries
- Voice input requires explicit trigger + confirmation
- API keys stored locally in `.env`, never logged or transmitted beyond AI endpoint
