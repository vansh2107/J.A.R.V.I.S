# System Architecture

## Command Execution Pipeline

```
USER INPUT (keyboard or voice)
    ↓
LAYER -0: FRIDAY / VISION INTERCEPT  ← absolute first check
  • Any command starting with "friday" or "vision"
  • Routed directly to VisionAgent — no JARVIS logic runs
  • VisionAgent lazy-initialised on first use
  • Returns immediately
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
    ↓
LAYER -1c: TASK DELETION CONFIRMATION
  • "yes" / "no" / "cancel" etc.
  • Resolves pending task delete after "task N is done"
  • Returns immediately if consumed
    ↓ [only if not a confirmation]
LAYER 0: SPECIAL COMMANDS
  • Logout phrases → end-of-day tracking
  • Task reminder (set tasks / show tasks / task N is done)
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
  • screenshot / take screenshot / capture screen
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
         │                └── TaskReminder.announce_pending_tasks()  — pending tasks after briefing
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
         │       ├── monitor_loop()        — instance method, daemon thread
         │       ├── _on_wa_notification() — winsdk callback: print + speak + suggest
         │       ├── handle_new_message()  — title-polling fallback handler
         │       ├── generate_reply()      — personal dict → AI fallback
         │       └── handle_confirmation() — "send it" / "cancel" intercept
         │
         ├── TranslationEngine    — Google Translate (no key)
         │
         ├── DataAnalyzer         — CSV/Excel analysis + chart + prediction
         │
         ├── ScreenshotCapture    — _take_screenshot() module-level helper
         │       ├── shared_hud.root.withdraw()   — hide HUD before capture
         │       ├── pyautogui.screenshot()        — full-screen capture
         │       ├── shared_hud.root.deiconify()  — restore HUD (always)
         │       └── saves to screenshots/screenshot_YYYY-MM-DD_HH-MM-SS.png
         │
         ├── YouTubeSubscriptions — daily subscription video updates
         │
         ├── SuggestionEngine     — post-execution hybrid AI + rule suggestions
         │
         ├── RoutineEngine        — named command sequences
         │
         ├── TaskReminder         — persistent daily task reminders
         │       ├── add_tasks()              — store tasks in memory.json
         │       ├── get_pending_tasks()      — rollover: date <= today + incomplete
         │       ├── complete_task_by_index() — mark done by display index
         │       ├── delete_task_by_id()      — permanent removal
         │       └── announce_pending_tasks() — silent if none, overdue marker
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
         ├── JarvisHUD            — persistent always-on HUD widget (jarvis_hud.py)
         │       ├── show_persistent()         — starts once at JARVIS startup
         │       ├── activate()                — expand to active state (380×420)
         │       ├── close()                   — collapse to idle (380×220), no destroy
         │       ├── force_close()             — actually destroys the window
         │       ├── hide_for_screenshot()     — withdraw() for screenshot capture
         │       ├── restore_after_screenshot()— deiconify() after capture
         │       └── set_command_callback()    — routes HUD input to handle_command()
         │
         ├── VisionAgent (FRIDAY) — screen automation agent (vision/vision/agent.py)
         │       ├── start()                   — starts ScreenMonitor background thread
         │       ├── run_task(task)            — multi-step task loop with AI planning
         │       ├── analyze_screen(question) — vision model screen description
         │       ├── handle_command(command)  — routes to run_task or analyze_screen
         │       ├── _two_pass_click(params)  — DPI-aware precise element clicking
         │       ├── _find_and_close_tab()    — two-pass tab locate + Ctrl+W
         │       ├── _hud_activate/status/done/hide/restore() — JarvisHUD bridge
         │       └── _jarvis_speak/_jarvis_listen() — JARVIS voice bridge
         │
         ├── AIBrain              — Groq vision + planning (vision/vision/ai_brain.py)
         │       ├── plan_next_action()        — PLANNER_SYSTEM_PROMPT + vision model
         │       ├── find_element()            — FIND_ELEMENT_PROMPT + grid screenshot
         │       └── analyze_screen()          — vision model screen description
         │
         ├── ScreenMonitor        — background screen capture (vision/vision/monitor.py)
         │       ├── start()                   — daemon thread, 1 capture/sec
         │       ├── get_latest()              — cached base64 screenshot
         │       └── get_latest_with_grid()    — fresh capture with 50px coord grid
         │
         ├── ActionExecutor (FRIDAY) — mouse/keyboard actions (vision/vision/actions.py)
         │       ├── _detect_dpi_scale()       — GetDeviceCaps(LOGPIXELSX) / 96
         │       ├── _click/_right_click/_double_click() — smooth move + DPI convert
         │       ├── _open_app/_open_url()     — app launch + Brave URL open
         │       ├── _close_app/_close_tab/_close_window() — taskkill / Ctrl+W / Alt+F4
         │       └── _type/_press/_scroll/_wait() — keyboard and scroll actions
         │
         └── whatsapp_listener    — winsdk toast notification reader (whatsapp_listener.py)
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
JarvisEngine.__init__()
  → self.whatsapp_intelligence = WhatsAppIntelligence()
  → threading.Thread(target=monitor_loop, daemon=True).start()
    ↓
monitor_loop() — tries winsdk notification listener first:
    ↓
whatsapp_listener.listen_notifications(callback)
  → UserNotificationListener.current.request_access_async()
      ├─ ALLOWED → poll get_notifications_async(TOAST) every 1s
      │            filter app name contains "whatsapp"
      │            extract texts via ToastGeneric binding
      │            _parse_notification(texts):
      │              direct: texts[0]=sender, texts[1]=message
      │              group:  texts[0]=group, texts[1]="Sender: msg"
      │            dedup by notification ID + (sender, message) deque
      │            → callback(sender, message)
      │                → _on_wa_notification(sender, message)
      │                    → print announce to terminal (GREEN)
      │                    → threading.Thread(target=speak, ...) — non-blocking
      │                    → generate_reply(sender, message)
      │                    → set _pending_reply + _pending_timestamp
      │                    → print suggestion (MAGENTA) + speak in thread
      └─ DENIED → fall back to Chrome title polling (2s interval)
                  _extract_unread_count(title) — count-delta detection
                  fires only when count INCREASES
                  resets when count drops to 0
    ↓
User types "send it"
    ↓
Layer -1: handle_confirmation("send it") → True (consumed)
  → expiry check (60s)
  → WhatsAppMessenger.send(name, message)
      → contact verification ≥ 55% fuzzy match
      → coordinate-based message box click
      → clipboard paste + Enter
  → _pending_reply = None
  → jarvis_say("Message sent, Boss.")
```

---

## Data Flow: JarvisHUD (Persistent Widget)

```
JarvisEngine.__init__()
  → shared_hud.show_persistent()   — starts Tk thread once, stays open
  → shared_hud.set_command_callback(self.handle_command)
    ↓
jarvis_hud.py — Tk thread running mainloop()
  Idle state (380×220):
    • Arc reactor animation
    • Clock, JARVIS label, STANDBY badge
    • Command input bar at bottom
    • hud_position.json loaded → window placed at saved position
    ↓
User types in HUD command input → presses Enter
  → set_command_callback fires handle_command(text) in daemon thread
    ↓
During query automation:
  shared_hud.activate(query, platforms)  → expands to 380×420
  shared_hud.update_status("SCANNING")
  shared_hud.set_progress(50)
  shared_hud.update_answer(result)
  shared_hud.close(delay=5.0)           → collapses back to idle after 5s
    ↓
Drag:
  ButtonPress-1 on canvas/root → _on_drag_start (stores x_root, y_root)
  B1-Motion → _on_drag_motion (delta from x_root, clamp to screen)
  ButtonRelease-1 → _on_drag_end (saves position to hud_position.json)
```

---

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

## Data Flow: Screenshot

```
User: "take screenshot"
    ↓
LAYER 1: starts with "take screenshot" → is_manual_command = True
    ↓
ActionExecutor.execute_manual()
  → _SCREENSHOT_TRIGGERS match → _take_screenshot(command)
      │
      ├─ shared_hud.root.withdraw()       — hide HUD
      ├─ shared_hud.root.update_idletasks() — flush Tk event queue
      ├─ time.sleep(0.15)                 — wait for compositor
      ├─ pyautogui.screenshot()           — capture full screen (HUD excluded)
      ├─ shared_hud.root.deiconify()      — restore HUD (always, even on failure)
      ├─ os.makedirs("screenshots/", exist_ok=True)
      ├─ screenshot.save("screenshots/screenshot_YYYY-MM-DD_HH-MM-SS.png")
      └─ jarvis_say("Screenshot captured, Boss. Saved as ...")
    ↓
JarvisLogger.log_action({ intent: "screenshot", file: filepath, success: True })
```

Also reachable via AI routing when `intent == "screenshot"` is returned by IntentRouter.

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
    ↓
run_briefing()  [in main()]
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
  → TaskReminder.announce_pending_tasks(memory)
      → get_pending_tasks(): date <= today AND completed=false
      → sorted: oldest date first, then by id
      → silent if no pending tasks
      → prints numbered list with [overdue] marker for past dates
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

## Close App Resolution (Manual & AI)

```
Manual Close Command ("close x")
    │
    ├─ target = "tab" / "this tab" → pyautogui ctrl+w
    ├─ target in WEB_APPS          → gw.getWindowsWithTitle(target).close()
    ├─ target fallback             → os.system(taskkill)
    └─ target = None               → SystemActions.close_app(None)

SystemActions.close_app(target) (AI Routed)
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
  "command_frequency": { "command_text": count },
  "tasks": [
    {
      "id": 1,
      "text": "practice maths",
      "date": "YYYY-MM-DD",
      "completed": false,
      "created_at": "YYYY-MM-DD HH:MM:SS"
    }
  ]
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

## Data Flow: FRIDAY / Vision

```
User: "friday open word and type hello world"
    ↓
LAYER -0: cmd_lower.startswith("friday ") → True
  task = "open word and type hello world"
    ↓
JarvisEngine._vision_agent is None → first use:
  sys.path.insert(0, "vision/")
  from vision.agent import VisionAgent
  _vision_agent = VisionAgent(voice_enabled=False)
  _vision_agent.start()  → ScreenMonitor.start() (1 capture/sec)
    ↓
_vision_agent.run_task("open word and type hello world")
  _jarvis_speak("On it.", blocking=False)
  shared_hud.activate(query="FRIDAY: open word...", platforms=[])
    ↓
  Step 1:
    shared_hud.hide_for_screenshot()
    screenshot_b64 = monitor.get_latest()
    shared_hud.restore_after_screenshot()
    AIBrain.plan_next_action(task, screenshot, step=1, history=[])
      → Groq vision model → { action: "open_app", params: {name: "word"} }
    ActionExecutor.execute("open_app", {name: "word"})
      → subprocess.Popen("start winword", shell=True)
      → time.sleep(2)
    task_actions.append("open_app({name: word}) → Opened word")
    shared_hud.set_progress(4)   # 1/20 * 90 = 4%
    ↓
  Step 2:
    screenshot_b64 = monitor.get_latest()  # Word start screen visible
    AIBrain.plan_next_action(...)
      → { action: "screenshot", params: {} }  # confirm Word loaded
    ↓
  Step 3:
    AIBrain.plan_next_action(...)
      → { action: "click_element",
          params: {description: "Blank document template"} }
    _two_pass_click({description: "Blank document template"})
      → monitor.get_latest_with_grid()  # fresh capture with 50px grid
      → AIBrain.find_element(grid_b64, "Blank document template")
          → Groq vision → { found: true, x: 320, y: 210 }
      → dpi_scale = GetDeviceCaps(LOGPIXELSX) / 96  (e.g. 1.25)
      → log_x = 320 / 1.25 = 256, log_y = 210 / 1.25 = 168
      → pyautogui.moveTo(256, 168, duration=0.4)
      → pyautogui.click(256, 168)
    ↓
  Step 4–N: type verification, type("hello world"), done()
    ↓
  result.startswith("DONE:")
    _jarvis_speak("Typed hello world in Word.")
    shared_hud.update_answer("Typed hello world in Word.")
    shared_hud.set_progress(100)
    shared_hud.close(delay=4.0)
    _session_history.append("[TASK: open word...] → Done: Typed hello world")
```

---

**Last updated:** 2026-05-08
