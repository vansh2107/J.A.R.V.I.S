# System Architecture

## Command Execution Pipeline

```
USER INPUT (keyboard or voice)
    ↓
LAYER -1: WHATSAPP REPLY CONFIRMATION
  • "send it" / "cancel" / "discard" etc.
  • Expiry check (60s auto-clear)
  • Returns immediately if consumed
    ↓
LAYER -1b: YOUTUBE "PLAY IT"
  • "play it" / "play the video" / "open it" etc.
  • Opens first pending subscription video
  • Returns immediately if consumed
    ↓ [only if not a confirmation]
LAYER 0: SPECIAL COMMANDS
  • Logout phrases → end-of-day tracking
  • Routine management (set/activate/list/delete/edit)
  • Scheduler (schedule/list scheduled/delete scheduled)
  • Fast chat (greetings)
    ↓
LAYER 1: MANUAL COMMAND DETECTION  ← highest priority, no AI
  • play / song / video / music
  • open / launch / start / close / go to
  • pause / resume / next / previous / skip
  • mute / unmute / volume
  • reply / send message / whatsapp
    ↓ [only if not manual]
LAYER 1.5: SEARCH INTERCEPT
  • Real-time keywords (news, latest, score, price…)
  • Runs AI routing first to check for QueryAutomation
    ↓ [only if not search]
LAYER 2: AI ROUTING (Groq / Grok)
  ├─ command  → ActionExecutor.execute()
  ├─ query    → QueryAutomation (≥85% confidence)
  └─ chat     → ChatManager / SearchManager
    ↓
POST-EXECUTION
  • SuggestionEngine — 1 smart suggestion
  • JarvisLearner — adaptive preference update (1-in-3 chance)
```

---

## Component Map

```
┌──────────────────────────────────────────────────────────┐
│  JarvisEngine                                            │
│  • handle_command()  — main dispatch loop                │
│  • memory: JarvisMemory                                  │
│  • routine_engine: RoutineEngine                         │
└──────────────────────────────────────────────────────────┘
         │
         ├── BehaviorTracker      — daily start/end, usage tracking
         │       └── daily_briefing()  — weather + news + trending
         │
         ├── IntentRouter         — AI classification (Groq/Grok)
         │       └── _ollama_fallback()  — local TinyLlama fallback
         │
         ├── QueryAutomation      — platform opening for queries
         │       └── 4 intent types × 10 domains × max 2 platforms
         │
         ├── SearchManager        — real-time data (Serper + NewsAPI)
         │
         ├── ActionExecutor       — command dispatch
         │       ├── execute_manual()   — deterministic path
         │       └── execute()          — AI-data path
         │
         ├── SystemActions        — OS-level actions
         │       ├── open_app()         — 7-priority resolution chain
         │       ├── close_app()        — intent-aware close
         │       └── open_url()         — browser launch
         │
         ├── MediaSearcher        — YouTube/Spotify playback
         │       └── play_song()        — tab reuse + auto-minimize
         │
         ├── MediaController      — playback controls
         │       └── execute_control()  — platform-aware keys
         │
         ├── WhatsAppMessenger    — WhatsApp Web send automation
         │
         ├── WhatsAppIntelligence — background message monitor + AI reply
         │       ├── monitor_loop()       — daemon thread, polls every 10s
         │       ├── get_unread_chats()   — win32gui title badge detection
         │       ├── handle_new_message() — notify + suggest reply
         │       ├── generate_reply()     — personal dict → AI fallback
         │       └── handle_confirmation()— "send it" / "cancel" intercept
         │
         ├── TranslationEngine    — Google Translate (no key)
         │
         ├── DataAnalyzer         — CSV/Excel analysis + chart + prediction
         │
         ├── YouTubeSubscriptions — daily subscription video updates
         │
         ├── SuggestionEngine     — post-execution behavior suggestions
         │
         ├── RoutineEngine        — named command sequences
         │
         ├── SchedulerEngine      — Windows Task Scheduler integration
         │
         ├── LocalAppCache        — Start Menu + Program Files scan
         │
         ├── FileOpener           — user directory + drive file scan
         │
         ├── RateLimiter          — Groq free-plan limit enforcement
         │
         ├── JarvisLearner        — adaptive preference updates
         │
         └── JarvisHUD            — floating status overlay (jarvis_hud.py)
```

---

## Data Flow: Query Automation

```
User: "ipl score today"
    ↓
IntentRouter.route()
  → type: "query"
  → intent_type: "real_time"
  → domain: "sports"  (detected from "score", "ipl")
  → open_platforms: true
  → confidence: 95%
    ↓
QueryAutomation.should_automate()  → confidence ≥ 85% ✅
    ↓
handle_command() — query_to_automate block:
  SearchManager.answer_with_realtime("ipl score today")
    → Serper API → live match data → AI summary
    ↓
  Validate:
    ├─ Live data confirmed → jarvis_say(response, GREEN)
    └─ INSUFFICIENT_DATA  → jarvis_say("Couldn't verify...", YELLOW)
    ↓
  intent_type == "real_time" → force open_platforms = True
    ↓
QueryAutomation.execute_automation()
  → INTENT_PLATFORM_MAP["real_time"]["sports"]
  → ["google_search_sports", "crex"]
  → SystemActions.open_url() × 2
    ↓
SuggestionEngine.generate()  → 1 suggestion (magenta)
```

---

## Data Flow: Manual Command

```
User: "play halka halka on brave"
    ↓
LAYER 1: starts with "play" → is_manual_command = True
    ↓
ActionExecutor.execute_manual()
  → CommandParser.parse_play()
      query = "halka halka"
      browser = "brave"
  → resolve_browser("play_song", {browser: "brave"}) → "brave"
  → BehaviorTracker.track_song(memory, "halka halka")
  → MediaSearcher.play_song("halka halka", platform="youtube", browser_exec="brave")
      → YoutubeSearch → direct video URL
      → Tab reuse check → open/navigate
      → Minimize window
  → memory.last_song = "halka halka"
  → JarvisLogger.log_action(...)
    ↓
SuggestionEngine.generate()  → 1 suggestion
JarvisLearner.update_preferences_from_logs()  (1-in-3)
```

---

## Data Flow: WhatsApp Intelligence

```
Background thread (every 10s)
    ↓
WhatsAppIntelligence.get_unread_chats()
  → win32gui.EnumWindows → find title containing "WhatsApp"
  → parse "(N) WhatsApp" or "(N) Adish - WhatsApp"
  → returns [{"name": "Adish", "message": "[3 unread]", "count": 3}]
    ↓
key = "Adish:[3 unread]" not in _seen → new message
    ↓
handle_new_message(chat)
  → _pending_reply is None? → proceed
  → jarvis_say("Adish sent 3 new messages.")
  → generate_reply("Adish", ...)
      → _PERSONAL_REPLIES.get("adish") → "bhai aa ja 😂"
  → _pending_reply = {"name": "Adish", "message": "bhai aa ja 😂"}
  → _pending_timestamp = time.time()
  → jarvis_say('Suggested reply: "bhai aa ja 😂" — say "send it" to confirm.')
    ↓
User types "send it"
    ↓
Layer -1: handle_confirmation("send it") → True (consumed)
  → expiry check: age < 60s ✅
  → WhatsAppMessenger.send("Adish", "bhai aa ja 😂")
      → contact verification ≥ 55% fuzzy match
      → coordinate-based message box click
      → clipboard paste + Enter
  → _pending_reply = None
  → jarvis_say("Message sent, Boss.")
```

---

## Data Flow: WhatsApp Send (manual command)

```
User: "translate hello to hindi"
    ↓
LAYER 2: AI routing
  → intent: "translate"
  → entities: { text: "hello", target_language: "hindi" }
    ↓
ActionExecutor.execute()
  → TranslationEngine.translate("hello", "hindi")
      → resolve "hindi" → "hi"
      → GET translate.googleapis.com/translate_a/single?sl=auto&tl=hi&q=hello
      → returns ("नमस्ते", "en")
  → jarvis_say('"hello" in Hindi is "नमस्ते"', Colors.GREEN)
  → JarvisLogger.log_action(...)
```

---

## Data Flow: Data Analysis

```
User: "analyze sales.csv"
    ↓
LAYER 2: AI routing
  → intent: "analyze_data"
  → entities: { file: "sales.csv" }
    ↓
ActionExecutor.execute()
  → Resolve path → C:\...\J.A.R.V.I.S\sales.csv
  → DataAnalyzer.load_file()  → DataFrame
  → DataAnalyzer.analyze()    → insights list
  → DataAnalyzer.generate_chart()  → chart.png (auto-opened)
  → DataAnalyzer.predict()    → next value
  → JarvisLogger.log_action(...)
```

---

## Data Flow: Daily Briefing

```
First launch of the day
    ↓
BehaviorTracker.handle_daily_start(memory)
  → memory.last_active_date != today → proceed
  → Set last_active_date = today, save
  → start_time_analysis()
  → daily_insight()
  → daily_briefing()
      ├── SearchManager.answer_with_realtime("weather today Ahmedabad")
      ├── SearchManager.answer_with_realtime("latest news India today")
      ├── SearchManager.answer_with_realtime("trending topics India today")
      └── YouTubeSubscriptions.show_updates(memory)
              → fetch_latest_videos(memory.youtube_channels)
              → get_new_videos(memory, all_videos)
              → announce up to 3 new videos
              → mark_seen(memory, all_videos)
              → _pending_videos = new_videos[:3]
```

---

## Open App Resolution Chain (7 Priorities)

```
open_app(target)
    │
    ├─ P0: force_browser=True → skip local checks
    ├─ P1: LocalAppCache.find()     — Start Menu + Program Files scan
    ├─ P1.5: FileOpener.find()      — user directories + drives
    ├─ P2: WINDOWS_APPS dict        — UWP / URI / built-in exe
    ├─ P3: _find_local_path()       — PATH + targeted exe scan
    ├─ P4: is_url() → open_url()    — direct URL
    ├─ P5: WEB_APPS dict            — 55+ pre-mapped web apps
    ├─ P6: domain guess             — try <target>.com
    └─ P7: Google search fallback
```

---

## Close App Intent Detection

```
close_app(target)
    │
    ├─ "tab" / "this tab" / "current tab" → _close_tab_only()
    ├─ "browser" / "app" / "application"  → _close_app_only()
    ├─ "web"                               → _close_tab_only()
    └─ default                             → _close_smart()
                                              (app first, tab fallback)
```

---

## Memory Schema (memory.json)

```json
{
  "last_command": "string",
  "last_app": "string",
  "last_song": "string",
  "last_platform": "youtube | spotify",
  "last_browser": "chrome | brave | edge | ...",
  "daily_requests": 0,
  "daily_tokens": 0,
  "last_reset_date": "YYYY-MM-DD",
  "day_start_time": "HH:MM",
  "day_end_time": "HH:MM",
  "last_active_date": "YYYY-MM-DD",
  "base_start_time": "HH:MM",
  "base_sleep_time": "HH:MM",
  "music_preferences": { "song_name": count },
  "browser_usage": { "browser_name": count },
  "app_usage": { "app_name": count },
  "command_frequency": { "command_text": count }
}
```

---

## AI Provider Detection

`IntentRouter._get_ai_config()` auto-detects the provider from the key prefix:

| Key prefix | Provider | Model |
|------------|----------|-------|
| `gsk_...` | Groq | `llama-3.3-70b-versatile` |
| anything else | xAI (Grok) | `grok-beta` |

Set in `.env`:
```
XAI_API_KEY=gsk_...   # Groq key
XAI_API_KEY=xai-...   # xAI key
```

---

## Headless / Scheduled Mode

```bash
python jarvis.py --run "play lofi"
```

- Voice output disabled automatically
- No terminal UI
- Executes single command and exits
- Used by Windows Task Scheduler
- Logs to `logs.json`

---

**Last updated:** 2026-05-04
