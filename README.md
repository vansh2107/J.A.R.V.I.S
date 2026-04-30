# J.A.R.V.I.S. Hybrid AI Engine

> Just A Rather Versatile Interface System — a fast, reliable Windows assistant that combines instant command execution with cloud and local AI.

---

## What It Is

JARVIS is a terminal-based personal assistant for Windows. It handles system commands instantly without touching AI, and only calls the AI brain for natural language queries or unknown intents.

**Three-layer execution model:**

1. **Instant manual rules** — play, open, close, media controls, routines, scheduling → zero latency, zero API cost
2. **Cloud AI** — Grok (xAI) or Groq (Llama-3.3-70B) for intent routing and chat
3. **Local AI fallback** — Ollama TinyLlama when rate limits hit or internet is unavailable

---

## Quick Start

### 1. Install dependencies

```bash
pip install pywin32 psutil pyautogui requests SpeechRecognition PyAudio youtube-search-python python-dotenv pyttsx3
```

### 2. Create `.env`

```env
XAI_API_KEY=your_key_here
```

Supports both Groq keys (`gsk_...`) and Grok/xAI keys (`xai-...`) — auto-detected.

### 3. Optional: local AI fallback

```bash
# Install Ollama from https://ollama.com, then:
ollama run tinyllama
```

### 4. Run

```bash
# Interactive mode (with voice)
python jarvis.py

# Interactive mode (silent — no voice output)
python jarvis.py --no-voice

# Headless / scripted mode (single command, then exit — always silent)
python jarvis.py --run "play lofi hip hop"
python jarvis.py --run "activate work mode"
```

---

## Command Reference

### Media

| Command | Action |
|---|---|
| `play <song>` | Search and play on YouTube (default) |
| `play <song> on spotify` | Play on Spotify |
| `play <song> on brave` | Open in Brave browser |
| `pause` | Pause playback (OS media key) |
| `resume` | Resume playback |
| `next` / `skip` | Next track |
| `previous` / `prev` | Previous track |

Media controls use **OS-level SMTC keys** — they work in the background without focusing any window. If the system key has no detected effect, JARVIS automatically falls back to focusing the existing media window and sending the correct shortcut (`k`/`l`/`j` for YouTube, media keys for Spotify).

### Apps

| Command | Action |
|---|---|
| `open <app>` | Launch application or website |
| `launch <app>` | Same as open |
| `go to <app>` | Focus existing window (no relaunch) |
| `close <app>` | Terminate app by process name |
| `close this app` | Terminate currently focused window |
| `open it again` | Reopen last used app (from memory) |

`open_app` resolves targets in this order:

1. **Local install** — checks PATH and common install dirs for a matching `.exe`
2. **Direct URL** — if target looks like a URL (`github.com/user`, `https://...`, `www....`), opens it immediately
3. **Known web app map** — 55+ pre-mapped URLs (Claude, Instagram, Gmail, GitHub, Netflix, etc.)
4. **Domain guess** — tries `https://<target>.com` with a fast HEAD request (2s timeout)
5. **Google search** — last resort only, prints a warning when used

Direct URL examples:
```
open https://github.com/user/repo   → opens immediately
open www.instagram.com              → opens immediately
open youtube.com                    → opens immediately
open github.com/user                → opens immediately
```

### Routines

| Command | Action |
|---|---|
| `set routine <name>` | Create a new multi-step routine |
| `activate <name>` | Execute a saved routine |
| `list routines` | Show all saved routines |
| `delete routine <name>` | Delete a routine |
| `remove routine <name>` | Same as delete routine |

**Creating a routine:**
```
INPUT > set routine work mode
  Step 1 > open brave
  Step 2 > play lofi hip hop
  Step 3 > what's the weather in ahmedabad
  Step 4 > open vscode
  Step 5 > done
JARVIS: Routine 'Work Mode' saved with 4 step(s), Sir.
```

**Running a routine:**
```
INPUT > activate work mode
JARVIS: Starting routine: Work Mode, Sir.
  Step 1: Open brave
  Step 2: Play lofi hip hop
  Step 3: What's the weather in ahmedabad
  Step 4: Open vscode
JARVIS: Routine completed, Sir.
```

Steps can be any valid JARVIS input — manual commands, AI queries, or a mix of both. Each step runs through the full `JarvisEngine.handle_command()` pipeline. Failed steps are skipped without aborting the routine. Recursive `activate` calls inside a routine are blocked to prevent infinite loops. Routines are stored in `routines.json`.

### Scheduling

| Command | Action |
|---|---|
| `schedule <command> at <time>` | One-time scheduled task |
| `schedule <command> everyday at <time>` | Runs every day |
| `schedule <command> daily at <time>` | Same as everyday |
| `schedule <command> weekdays at <time>` | Mon–Fri |
| `schedule <command> weekends at <time>` | Sat–Sun |
| `schedule <command> monday at <time>` | Specific day(s) |
| `delete scheduled <name>` | Delete a scheduled task |
| `list scheduled` | Show all JARVIS scheduled tasks |

Scheduling delegates to **Windows Task Scheduler** (`schtasks`) — JARVIS does not need to stay running. At the specified time, Windows launches `python jarvis.py --run "<command>"`, executes the command, and exits.

```
INPUT > schedule play lofi everyday at 21:00
JARVIS: Scheduled daily at 21:00, Sir.

INPUT > schedule open vscode weekdays at 9:00
JARVIS: Scheduled for weekdays at 09:00, Sir.

INPUT > schedule open brave weekends at 10:00
JARVIS: Scheduled for weekends at 10:00, Sir.

INPUT > schedule activate work mode monday at 8:30
JARVIS: Scheduled for MON at 08:30, Sir.

INPUT > schedule play lofi at 21:00
JARVIS: Task scheduled — 'play lofi' will run at 21:00, Sir.

INPUT > list scheduled
JARVIS: Scheduled JARVIS tasks:
  • JARVIS_play_lofi
  • JARVIS_open_vscode
  • JARVIS_open_brave

INPUT > delete scheduled play lofi
JARVIS: Scheduled task 'play lofi' deleted, Sir.
```

Accepted time formats: `21:00`, `9:00 PM`, `9 PM`, `9:30pm`, `9:30PM`.

Day keywords: `everyday`, `every day`, `daily` → `/sc daily` | `weekdays`, `weekends`, `monday`…`sunday` → `/sc weekly /d`

### System Info

| Command | Action |
|---|---|
| `what time is it` | Current time (IST) |
| `what's the date` | Current date |
| `weather in <city>` | Live weather via wttr.in |

## Voice I/O

**Input (speech → text):**
- Type `voice` or press `Ctrl+L` to activate the microphone
- Captured text is shown before execution — no accidental misfires

**Output (text → speech):**
- Every JARVIS response is spoken aloud via `pyttsx3` after being printed
- Speech runs on a background daemon thread — never blocks the main loop
- Responses over 400 characters are truncated before speaking
- ANSI colour codes are stripped before TTS so they aren't read aloud
- Disable with `--no-voice` flag or at runtime via `VoiceOutput.disable()`
- Headless/scheduled mode (`--run`) is always silent

```
INPUT > what time is it
JARVIS: The current time is 09:30 AM IST.   ← printed
                                             ← spoken simultaneously
```



### Other

| Command | Action |
|---|---|
| `hi` / `hello` / `hey` | Greeting (instant, no AI) |
| `exit` / `quit` | Shut down JARVIS |

---

## Architecture

```
python jarvis.py              python jarvis.py --run "<cmd>"
       │                                    │
       │ (interactive)                      │ (headless / scheduled)
       └──────────────┬─────────────────────┘
                      │
              JarvisEngine.handle_command()
                      │
    ┌─────────────────┼──────────────────────────────────┐
    │                 │                                  │
    ▼                 ▼                                  ▼
Routine cmds    Scheduler cmds                   Manual keywords
set/activate    schedule/delete                  play/open/close
list/delete     list scheduled                   pause/next/...
    │                 │                                  │
RoutineEngine   SchedulerEngine                 ActionExecutor
routines.json   → schtasks                      .execute_manual()
each step →     at trigger time:                    │         │
handle_command  jarvis.py --run             SystemActions  MediaSearcher
(recursive)                                 open/close     YouTube/Spotify
                                            media keys
                                            WEB_APPS map
                                                │
                                    local → URL detect → map → domain guess → Google
    │
    └── Everything else → IntentRouter (AI)
                              ├── Cloud: Grok / Groq
                              └── Fallback: Ollama TinyLlama
                                      └── ActionExecutor.execute()
                                          or ChatManager
```

### Key Classes

| Class | Responsibility |
|---|---|
| `JarvisEngine` | Main loop, command routing, all intercept blocks |
| `RoutineEngine` | Create, persist, execute, delete named routines |
| `SchedulerEngine` | Create/delete/list Windows scheduled tasks via `schtasks` |
| `ActionExecutor` | Maps commands to system actions (manual + AI paths) |
| `SystemActions` | OS-level ops: open, close, focus, media keys, weather, time |
| `MediaSearcher` | YouTube search + smart tab reuse, Spotify URI support |
| `IntentRouter` | AI intent parsing (Grok/Groq with Ollama fallback) |
| `ChatManager` | Conversational responses, fast-path greetings |
| `VoiceManager` | Speech-to-text via Google Speech Recognition |
| `VoiceOutput` | Text-to-speech via pyttsx3 (non-blocking, daemon thread) |
| `JarvisMemory` | Persistent state: last app, song, browser, platform, API usage |
| `JarvisLearner` | Adapts defaults from usage patterns in logs |
| `RateLimiter` | Tracks RPM/RPD/TPM/TPD against Groq free-tier limits |
| `JarvisLogger` | Appends structured action logs to `logs.json` |

---

## How Media Controls Work

**Primary path — background, no UI interruption:**
```
pause    → pyautogui.press("playpause")
next     → pyautogui.press("nexttrack")
previous → pyautogui.press("prevtrack")
```
These are Windows SMTC keys routed by the OS to whichever app registered as the active media session (Chrome, Brave, Spotify, VLC, etc.).

**Automatic fallback — if no window title change detected after 0.5s:**
- Locates the existing media window via `find_media_window()`
- Focuses it without opening anything new
- Sends the correct shortcut: `k` / `l` / `j` for YouTube, media keys for Spotify

---

## How Close App Works

```
close chrome      → finds all chrome.exe processes → psutil.terminate()
close this app    → gets foreground window PID     → psutil.terminate()
```

Protected processes that will never be closed:
`explorer.exe`, `winlogon.exe`, `csrss.exe`, `lsass.exe`, `services.exe`, `smss.exe`, `wininit.exe`

If `terminate()` doesn't exit within 3 seconds, escalates to `kill()`.

---

## Persistent Files

| File | Contents | Committed? |
|---|---|---|
| `memory.json` | Last app, song, browser, platform, API usage counters | No |
| `routines.json` | Named routines with steps and delays | No |
| `logs.json` | Last 100 action logs with timestamps | No |
| `.env` | `XAI_API_KEY` — never commit this | No |

All four are in `.gitignore`.

---

## Rate Limiting

Tracks Groq free-tier limits automatically:

| Limit | Value |
|---|---|
| Requests per minute | 30 |
| Tokens per minute | 12,000 |
| Requests per day | 1,000 |
| Tokens per day | 100,000 |

When any limit is approached, JARVIS switches to Ollama TinyLlama before hitting the cap — no sudden failures.

---

## Terminal UI

- **Blue** — recognized command keywords
- **Magenta** — chat / unknown input
- **Orange** — exit / quit
- Animated `Thinking...` spinner during AI calls
- `ESC` — clear current input
- `Ctrl + L` — activate voice input
- `Ctrl + C` — graceful shutdown

---

## Extending JARVIS

**Add a new manual command:**
1. Add the trigger keyword to `ActionExecutor.MANUAL_KEYWORDS`
2. Add a handler block in `ActionExecutor.execute_manual()`
3. Add any OS-level logic as a `@staticmethod` in `SystemActions`

**Add a new web app shortcut:**
Add an entry to `SystemActions.WEB_APPS`:
```python
"notion": "https://www.notion.so",
```

**Add a new AI intent:**
1. Add the intent name to the `IntentRouter.route()` prompt examples
2. Handle it in `ActionExecutor.execute()` under Scenario A

**Add a new scheduled task programmatically:**
```python
SchedulerEngine.schedule("my task", "22:00", "play jazz")
```

---

## Privacy

- All commands processed locally — no data sent anywhere for manual commands
- AI is only called for non-command queries
- Voice input requires explicit trigger and user confirmation before execution
- API key stored locally in `.env`, never logged or transmitted beyond the AI endpoint
