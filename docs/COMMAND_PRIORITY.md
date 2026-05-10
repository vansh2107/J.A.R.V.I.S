# Command Priority

Every command passes through a strict layered routing pipeline. Higher layers intercept first — lower layers only run if nothing above them matched.

---

## Routing Pipeline

```
USER INPUT
    │
    ▼
Layer -0   VISION / FRIDAY intercept
           "vision ..." / "friday ..." → VisionAgent, return immediately
    │
    ▼
Layer -1A  ACTION CONTEXT RESOLUTION  ← NEW
           action_ctx.resolve(cmd)
           "send it" → execute pending WhatsApp reply
           "yes"     → confirm pending task deletion
           "play it" → replay last media
           "open it" → reopen last URL / file / app
           "close it"→ close active app
           High-confidence direct execution, no AI call
    │
    ▼
Layer -1   WHATSAPP REPLY CONFIRMATION
           WhatsAppIntelligence.handle_confirmation()
           "send it" / "cancel" for pending reply
           (fallback if action_ctx had no pending action)
    │
    ▼
Layer -1c  TASK DELETION CONFIRMATION
           self._pending_task_delete check
           "yes" / "no" for task deletion
    │
    ▼
Layer -1b  YOUTUBE "PLAY IT"
           YouTubeSubscriptions.handle_play_it()
           "play it" after new video announcement
    │
    ▼
Layer 0    SPECIAL COMMANDS
           Logout detection (goodnight, logging out)
           Command frequency tracking
           Context engine logging
    │
    ▼
           CONTEXTUAL INTENT RESOLUTION
           context_engine.resolve_with_plan()
           "open my last used app" / "continue coding"
           persistent_memory.get_resume_plan() fallback
    │
    ▼
           OPEN / LAUNCH / START INTERCEPT  ← NEW
           CommandParser.parse_open()
           LauncherOrchestrator.launch()
           Handles all "open X", "open X in Y", "launch X"
           No AI call needed
    │
    ▼
           MEDIA CONTROL INTERCEPT
           pause / resume / skip / next / previous
           MediaController.execute_control()
    │
    ▼
           SYSTEM QUERY INTERCEPT
           "what time is it" / "what app is open" / "system health"
           Direct answers from live system data, no AI
    │
    ▼
           TASK / ROUTINE / SCHEDULE HANDLERS
           "show tasks" / "set routine" / "schedule ..."
           All handled deterministically
    │
    ▼
           SEARCH INTERCEPT
           SearchManager.is_search_query()
           Web search before AI routing
    │
    ▼
Layer 2    AI INTENT ROUTER
           IntentRouter.route() → Groq / xAI
           Extracts: type, intent, entities, confidence
           Routes to ActionExecutor.execute() or ChatManager
    │
    ▼
           QUERY AUTOMATION
           QueryAutomation.should_automate()
           Opens domain-specific platforms
    │
    ▼
           REALTIME FALLBACK
           SearchManager.needs_realtime()
           Live data for sports, weather, finance
    │
    ▼
           CHAT FALLBACK
           ChatManager.generate_ai_response()
           With conversation history + memory context
```

---

## Layer -1A: Action Context Resolution

This is the most important new layer. It resolves vague follow-up commands against structured pending actions and live session state — **before any AI call**.

### Priority order within Layer -1A

1. Pending actionable confirmation (WHATSAPP_REPLY, TASK_CONFIRMATION, etc.)
2. Active media context ("play it" → last song)
3. Active app/file/URL context ("open it" → last opened)
4. Last sender context ("reply to him" → last WhatsApp sender)

### Confidence threshold

If `confidence ≥ 0.92` → execute directly, no clarification.

See [Action Context](ACTION_CONTEXT.md) for full details.

---

## Deterministic vs AI-Routed

### Always deterministic (no AI call)

| Command pattern | Handler |
|---|---|
| `open X` / `launch X` / `start X` | `LauncherOrchestrator` |
| `play X` / `play X on Y` | `MediaSearcher.play_song()` |
| `pause` / `resume` / `skip` / `next` / `previous` | `MediaController` |
| `close X` | `SystemActions.close_app()` |
| `mute` / `unmute` | TTS control |
| `volume up/down` | `SystemActions.increase/decrease_volume()` |
| `send it` / `yes` (with pending action) | `action_ctx.execute()` |
| `show tasks` / `task N is done` | `TaskReminder` |
| `set routine` / `activate routine` | `RoutineEngine` |
| `schedule X` | `SchedulerEngine` |
| `take screenshot` | `_take_screenshot()` |
| `what time is it` | `SystemActions.get_time_info()` |
| `system health` | `self_healing.get_status()` |
| `translate X to Y` | `TranslationEngine` |

### AI-routed

| Intent | Example |
|---|---|
| `information_query` | "ipl score today" |
| `get_weather` | "weather in mumbai" |
| `analyze_data` | "analyze sales.csv" |
| `chat` | "what is a black hole" |
| Ambiguous open/play | When intent is unclear |

---

## Manual Keywords

Commands starting with any of these are detected before AI routing:

```
play  open  launch  start  pause  skip  resume  previous  next
go to  close  mute  unmute  silence  volume  increase volume
decrease volume  set routine  activate  list routines  delete routine
remove routine  update  add  schedule  delete scheduled  list scheduled
voice  reply  send message  whatsapp  screenshot  take screenshot
capture screen  hi  hello  hey  greetings
```

---

## Key Rules

**Never send media commands to AI.** `play X` always executes directly.

**Never send open commands to AI.** `open X` always goes through `LauncherOrchestrator`.

**Never ask clarification when action_ctx has high-confidence pending action.** Execute directly.

**AI is for ambiguous queries and chat only.** Everything with a known pattern is deterministic.

---

## See Also

- [Action Context](ACTION_CONTEXT.md) — Layer -1A detail
- [Launcher](LAUNCHER.md) — Open/launch routing
- [Architecture](ARCHITECTURE.md) — System design
