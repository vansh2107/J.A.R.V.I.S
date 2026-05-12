# System Architecture

## Architecture Overview

JARVIS uses a layered architecture with an event-driven core, modular feature modules, and two specialized subsystems (VISION and FRIDAY) that intercept commands before the main pipeline.

### 🏗️ Core Infrastructure (`core/`)

1. **[Event Bus](../core/event_bus.py)**: The central messaging hub.
   - **Pub/Sub**: Modules publish events (e.g., `AppChanged`) and subscribe to topics (e.g., `UserCommandReceived`).
   - **Thread-Safe**: Uses thread-safe queues and locks to handle parallel operations.
   - **Persistent**: All events logged to `Logs/event_history.jsonl` for replay and debug.
2. **[Startup Orchestrator](../core/startup_orchestrator.py)**: 10-stage sequential boot pipeline.
   - Eliminates race conditions by enforcing strict stage ordering.
   - Publishes `SystemBootStarted`, `GreetingCompleted`, `BriefingCompleted`, and `StartupSequenceCompleted` events.
3. **[Startup Guard](../core/startup_guard.py)**: Patches `jarvis_say()` during boot to defer non-critical output until the system is fully ready.
4. **[Self-Healing Engine](../core/self_healing.py)**: Watchdog + RetryExecutor + ResourceGuard for autonomous recovery.
5. **[Personality Manager](../core/personality.py)**: Adapts tone, verbosity, and humor based on ambient and emotional state.
6. **[Emotional Intelligence](../core/emotional.py)**: Infers frustration and urgency from command patterns and failures.
7. **[Ambient Manager](../core/ambient.py)**: Tracks presence, focus mode, and interruption sensitivity.
8. **[Dialogue State Manager](../core/dialogue_state.py)**: Maintains conversation history, entity carry-forward, and task stack.
9. **[Operational Manager](../core/operational.py)**: Execution tracing, agent heartbeats, and system health metrics.

---

### 🗂️ Component Map

```mermaid
graph TD
    User([User Input]) --> Main[jarvis.py]
    Main --> L0A[Layer -0A: VISION intercept]
    Main --> L0B[Layer -0B: FRIDAY intercept]
    Main --> L1[Layer 1: Manual commands]
    Main --> L2[Layer 2: AI routing]

    L0A --> VISION[VISION/agent.py]
    L0B --> FRIDAY[FRIDAY/friday_core/agent.py]

    subgraph Core Intelligence
        L2 --> AI[Modules/ai.py IntentRouter]
        AI --> Executor[Modules/executor.py]
        Executor --> System[Modules/system.py]
        Executor --> Media[Modules/media.py]
        Executor --> Launcher[Modules/launcher.py]
    end

    subgraph Background Services
        CE[Modules/context_engine.py]
        PM[Modules/persistent_memory.py]
        PI[Modules/proactive_intelligence.py]
        WA[Modules/whatsapp_listener.py]
    end

    subgraph Core Layer
        Bus((Event Bus))
        SH[core/self_healing.py Watchdog]
        Ambient[core/ambient.py]
        Emotional[core/emotional.py]
        Personality[core/personality.py]
    end

    Bus <--> CE
    Bus <--> Ambient
    Bus <--> Emotional
    Bus <--> Personality
    SH --> CE
```

### 📋 Module Reference

| Module | Responsibility | Key Classes |
|--------|----------------|-------------|
| `Modules/ai.py` | Intent routing & chat | `IntentRouter`, `ChatManager` |
| `Modules/context_engine.py` | Real-time world model | `ContextEngine`, `ContextSnapshot` |
| `Modules/persistent_memory.py` | Long-term memory | `PersistentMemoryEngine`, `HabitAnalyzer` |
| `Modules/proactive_intelligence.py` | Proactive alerts | `ProactiveIntelligence` |
| `Modules/launcher.py` | App/file/URL opening | `LauncherOrchestrator`, `IntentClassifier` |
| `Modules/executor.py` | Command execution | `ActionExecutor` |
| `Modules/media.py` | Media control | `MediaController` |
| `Modules/search.py` | Search wrappers | `SearchManager` |
| `Modules/whatsapp.py` | WhatsApp messaging | `WhatsAppMessenger` |
| `Modules/whatsapp_listener.py` | Notification listener | `listen_notifications` |
| `VISION/agent.py` | Vision orchestrator | `VisionAgent` |
| `VISION/ai_brain.py` | Groq vision model | `AIBrain` |
| `VISION/monitor.py` | Screen capture | `ScreenMonitor` |
| `FRIDAY/friday_core/agent.py` | Mobile interface | `FridayAgent` |
| `FRIDAY/friday_core/websocket_server.py` | WebSocket server | `FridayServer` |
| `FRIDAY/friday_core/command_router.py` | NL → action | `CommandRouter` |

---

## Command Execution Pipeline

```
USER INPUT (keyboard or voice)
    ↓
jarvis.py
    ↓
Layer -0A: cmd starts with "vision " → VisionAgent.run_task()  [returns immediately]
Layer -0B: cmd starts with "friday " → FridayAgent.run_task_sync()  [returns immediately]
    ↓
Layer 1: Manual command matching (play, open, close, screenshot, etc.)
    ↓
Layer 2: AI routing via IntentRouter.route()
  → intent detection (Groq/xAI/Ollama)
  → entity extraction
  → ActionExecutor.execute()
    ↓
VoiceAgent / jarvis_say() → Windows SAPI TTS
```

---

## Data Flow: Startup Orchestration

```
python jarvis.py
    ↓
JarvisEngine.__init__()
  → startup_guard.install_guard()     — patches jarvis_say() to defer output
  → context_engine.start()            — silent background polling begins
  → persistent_memory.on_startup()    — loads sessions.json (silent)
  → proactive_intelligence.start()    — starts scheduler (gated, silent)
    ↓
startup_orchestrator.run(jarvis)
  Stage 1: BOOTING       → silent core init, waits for context engine first poll
  Stage 2: GREETING      → 🔊 cinematic greeting banner + synchronous TTS
  Stage 3: BRIEFING      → 🔊 weather + news + trends (once/day)
  Stage 4: TASKS         → (handled inside briefing)
  Stage 5: CONTEXT       → 🔊 resume context ("You were coding 8h ago, Boss.")
  Stage 6: STATS         → (handled inside briefing)
  Stage 7: CONTENT       → 🔊 YouTube new video announcements
  Stage 8: READY         → final readiness signal
  Stage 9: BACKGROUND    → YouTube watcher + WhatsApp monitor start (silent)
  Stage 10: IDLE         → main input loop begins
    ↓
startup_guard.remove_guard()  — restores original jarvis_say()
    ↓
Main input loop begins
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
modules/whatsapp_listener.py — listen_notifications(callback)
  → UserNotificationListener.current.request_access_async()
      ├─ ALLOWED → poll get_notifications_async(TOAST) every 1s
      │            filter app name contains "whatsapp"
      │            extract texts via ToastGeneric binding
      │            dedup by notification ID + (sender, message) deque
      │            → callback(sender, message)
      │                → handle_new_message(sender, new_count)
      │                    [gated: only fires after boot completes]
      └─ DENIED → fall back to Chrome title polling (2s interval)
                  _extract_unread_count(title) — count-delta detection
                  fires only when count INCREASES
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
    • logs/hud_position.json loaded → window placed at saved position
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
  ButtonRelease-1 → _on_drag_end (saves position to logs/hud_position.json)
```

---

## Data Flow: Translation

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
      ├─ shared_hud.root.withdraw()         — hide HUD
      ├─ shared_hud.root.update_idletasks() — flush Tk event queue
      ├─ time.sleep(0.15)                   — wait for compositor
      ├─ pyautogui.screenshot()             — capture full screen (HUD excluded)
      ├─ shared_hud.root.deiconify()        — restore HUD (always, even on failure)
      ├─ os.makedirs("screenshots/", exist_ok=True)
      ├─ screenshot.save("screenshots/screenshot_YYYY-MM-DD_HH-MM-SS.png")
      └─ jarvis_say("Screenshot captured, Boss. Saved as ...")
    ↓
JarvisLogger.log_action({ intent: "screenshot", file: filepath, success: True })
```

---

## Data Flow: Daily Briefing

```
Startup Orchestrator — Phase 7
    ↓
run_briefing()
  → daily_briefing()
      ├── SearchManager.answer_with_realtime("weather today Ahmedabad")
      ├── SearchManager.answer_with_realtime("latest news India today")
      ├── SearchManager.answer_with_realtime("trending topics India today")
      └── YouTubeSubscriptions.show_updates(memory)
              → fetch_latest_videos(memory.youtube_channels)
              → get_new_videos(memory, all_videos)
              → announce up to 3 new videos
              → mark_seen(memory, all_videos)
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

## Memory Schema (`Logs/memory.json`)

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
- Logs to `logs/logs.json`

---

## Data Flow: Vision System

```
User: "vision open word and type hello world"
    ↓
LAYER -0A: cmd_lower.startswith("vision ") → True
  task = "open word and type hello world"
    ↓
JarvisEngine._vision_agent is None → first use:
  from VISION.agent import VisionAgent
  _vision_agent = VisionAgent(voice_enabled=False)
  _vision_agent.start()  → ScreenMonitor.start() (1 capture/sec)
    ↓
_vision_agent.run_task("open word and type hello world")
  _jarvis_speak("On it.", blocking=False)
  shared_hud.activate(query="VISION: open word...", platforms=[])
    ↓
  Step 1:
    screenshot_b64 = monitor.get_latest()
    AIBrain.plan_next_action(task, screenshot, step=1, history=[])
      → Groq vision model → { action: "open_app", params: {name: "word"} }
    ActionExecutor.execute("open_app", {name: "word"})
    ↓
  Step 2–N: verify, click, type, done()
    ↓
  result.startswith("DONE:")
    _jarvis_speak("Typed hello world in Word.")
    shared_hud.update_answer("Typed hello world in Word.")
```

## Data Flow: FRIDAY Mobile

```
User: "friday turn on flashlight"
    ↓
LAYER -0B: cmd_lower.startswith("friday ") → True
  task = "turn on flashlight"
    ↓
JarvisEngine._friday_agent is None → first use:
  from FRIDAY.friday_core.agent import FridayAgent
  _friday_agent = FridayAgent()
  _friday_agent.start_sync()
    → FridayServer starts on ws://0.0.0.0:8765/ws
    ↓
_friday_agent.run_task_sync("turn on flashlight")
  CommandRouter.route("turn on flashlight")
    → _route_flashlight() matches → action="flashlight_on", payload={}
    ↓
  FridayServer.send_command_threadsafe("flashlight_on", {})
    → WebSocket COMMAND message → Android FRIDAY app
    → app executes flashlight, sends RESULT { status: "ok" }
    ↓
  _handle_result() → _jarvis_speak("Flashlight on, Boss.")
```

---

**Last updated:** 2026-05-12
