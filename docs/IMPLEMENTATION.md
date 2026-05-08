# Implementation Reference

Technical implementation details for all JARVIS systems.

---

## Command Execution Pipeline

```python
# JarvisEngine.handle_command(command)

# Layer -1: WhatsApp reply confirmation (intercept)
if WhatsAppIntelligence.handle_confirmation(cmd_lower): return

# Layer -1c: Task deletion confirmation (intercept)
if self._pending_task_delete is not None:
    if cmd_lower in ("yes", "yeah", ...): delete task; return
    if cmd_lower in ("no", "cancel", ...): cancel; return
    self._pending_task_delete = None  # any other input clears state

# Layer 0: Special commands (no AI)
if BehaviorTracker.is_logout_command(cmd_lower): ...
BehaviorTracker.track_command(memory, command)
memory.last_command = command

# Task reminder commands
if cmd_lower.startswith(("set tasks for", "add tasks for", ...)): ...  # interactive entry
if cmd_lower in ("show tasks", "list tasks", "my tasks", ...): ...     # list pending
if re.match(r'(?:mark\s+)?task[\s\-](\d+)(?:\s+is)?\s+done', ...): ... # complete task

# Routine management
if cmd_lower.startswith("set routine"): ...
if cmd_lower.startswith("activate"): ...
if cmd_lower.startswith("list routines"): ...
if cmd_lower.startswith("delete routine"): ...
# Routine editing (remove/update/add step)
# Scheduler (schedule/list scheduled/delete scheduled)

# Fast chat (greetings)
fast_chat = ChatManager.get_fast_response(cmd_lower)

# Layer 1: Manual detection (deterministic, no AI)
media_keywords = ("play", "song", "video", "music")
is_media_command = any(cmd_lower.startswith(kw) for kw in media_keywords)
is_manual_command = cmd_lower.startswith(MANUAL_KEYWORDS) or is_media_command

if is_manual_command:
    ActionExecutor.execute_manual(context, command, memory)
    # Post-execution suggestion
    _suggestion = SuggestionEngine.generate(memory, intent, {})
    if _suggestion: jarvis_say(format_suggestion(_suggestion), Colors.MAGENTA)
    JarvisLearner.update_preferences_from_logs(memory)  # 1-in-3
    return

# Layer 1.5: Search intercept
if SearchManager.is_search_query(cmd_lower):
    ai_data_pre = IntentRouter.route(command)
    if not QueryAutomation.should_automate(ai_data_pre):
        response = SearchManager.answer_with_realtime(command)
        jarvis_say(response, Colors.MAGENTA)
        return

# Layer 2: AI routing
with LoadingAnimation():
    ai_data = IntentRouter.route(command)
    if QueryAutomation.should_automate(ai_data): query_to_automate = ai_data
    elif ai_data["type"] == "command" and confidence > 60: action_to_take = ai_data
    elif ai_data["type"] == "chat": response = ChatManager.generate_ai_response(command)
    else: response = ChatManager.get_response(command, context)

# Execute
if query_to_automate: ...  # AI answer + platform opening
elif action_to_take: ActionExecutor.execute(context, command, ai_data, memory)
elif response: jarvis_say(response)
else: # realtime fallback or chat fallback

# Post-execution suggestion (AI path)
if action_to_take or query_to_automate:
    _suggestion = SuggestionEngine.generate(memory, ai_intent, ai_entities)
    if _suggestion: jarvis_say(format_suggestion(_suggestion), Colors.MAGENTA)

JarvisLearner.update_preferences_from_logs(memory)
```

---

## Intent Router

### AI Prompt Structure

The prompt instructs the AI to return **only** a JSON object with these fields:

```
type: "command" | "query" | "chat"
intent: "open_app" | "play_song" | "media_control" | "system_action" |
        "get_system_info" | "get_weather" | "information_query" |
        "translate" | "analyze_data" | "none"
intent_type: "real_time" | "factual" | "explanation" | "entertainment"  (query only)
open_platforms: true | false  (query only)
entities: { app, song, platform, browser, info_type, location,
            query_text, query_category, text, target_language, file }
confidence: 0-100
```

### Provider Auto-Detection

```python
api_key = os.getenv("XAI_API_KEY")
if api_key.startswith("gsk_"):
    endpoint = "https://api.groq.com/openai/v1/chat/completions"
    model = "llama-3.3-70b-versatile"
else:
    endpoint = "https://api.x.ai/v1/chat/completions"
    model = "grok-beta"
```

### Fallback Chain

```
Primary AI (Groq/Grok)
    ↓ [429 or failure]
Ollama TinyLlama (localhost:11434)
    ↓ [unavailable]
{"type": "fallback", "confidence": 0}
```

---

## ActionExecutor.execute() — Intent Handlers

```python
if intent == "open_app":      SystemActions.open_app(app, browser)
if intent == "play_song":     MediaSearcher.play_song(song, platform, browser)
if intent == "get_system_info": SystemActions.get_time_info(info_type)
if intent == "get_weather":   SystemActions.get_weather_info(location)
if intent == "translate":     TranslationEngine.translate(text, target)
if intent == "analyze_data":  DataAnalyzer.load_file() → analyze() → chart() → predict()
if intent == "screenshot":    _take_screenshot(command)
# Fallback: ActionExecutor.execute_manual() rule-based path
```

---

## resolve_browser() Rule

```python
def resolve_browser(intent: str, entities: dict) -> str:
    if entities.get("browser"):   return entities["browser"]
    if intent == "play_song":     return "brave"
    return "chrome"
```

Applied in:
- Manual `play` handler
- AI `play_song` handler
- `QueryAutomation.execute_automation()`

---

## TranslationEngine

```python
# Endpoint: translate.googleapis.com/translate_a/single
# No API key required (gtx client)
# sl=auto → source language auto-detected
# Returns: (translated_text, detected_lang_code)

TranslationEngine.LANG_CODES  # 60+ language name → BCP-47 code mappings
TranslationEngine._resolve_lang_code("hindi") → "hi"
TranslationEngine.translate("hello", "hindi") → ("नमस्ते", "en")
```

---

## _take_screenshot()

```python
# Module-level helper in jarvis.py
# Called from: execute_manual() (manual keywords) and execute() (AI intent)

# Trigger keywords (manual path)
_SCREENSHOT_TRIGGERS = (
    "take screenshot", "take a screenshot", "capture screen",
    "screenshot this", "screenshot", "capture screenshot",
)

# Execution sequence (atomic — HUD always restored)
shared_hud.root.withdraw()          # 1. Hide HUD
shared_hud.root.update_idletasks()  # 2. Flush Tk event queue
time.sleep(0.15)                    # 3. Wait for compositor
pyautogui.screenshot()              # 4. Capture full screen
shared_hud.root.deiconify()         # 5. Restore HUD (always)
os.makedirs("screenshots/", ...)    # 6. Ensure output dir exists
screenshot.save(filepath)           # 7. Save PNG
jarvis_say("Screenshot captured...") # 8. Confirm

# Output path
screenshots/screenshot_YYYY-MM-DD_HH-MM-SS.png

# JarvisHUD methods used
JarvisHUD.hide_for_screenshot()      # thread-safe withdraw via after()
JarvisHUD.restore_after_screenshot() # thread-safe deiconify via after()
# _take_screenshot() calls root.withdraw/deiconify directly (synchronous)
```

---

## DataAnalyzer

```python
# Guards
_DATA_LIBS_AVAILABLE = True  # False if pandas/matplotlib/sklearn missing

# Methods
DataAnalyzer.load_file(path)          # pd.read_csv() or pd.read_excel()
DataAnalyzer.analyze(df)              # insights list + numeric_cols list
DataAnalyzer.generate_chart(df, cols) # matplotlib Agg → chart.png
DataAnalyzer.predict(df, cols)        # LinearRegression, min 5 rows
```

---

## SuggestionEngine

```python
# Class-level state
SuggestionEngine.last_suggestion = None  # prevents back-to-back repeats

# Suggestion sources (priority order)
# 1. App chaining: open whatsapp → suggest open instagram (if freq > 3)
# 2. Music preference: not play_song → suggest fav song
# 3. Top command: most frequent command in history
# 4. Time-based: 22:00–02:00 → suggest "play music"

SuggestionEngine.generate(memory, last_intent, entities) → str | None
format_suggestion(text) → str  # random JARVIS-tone phrase
```

---

## daily_briefing()

```python
def daily_briefing(memory):
    # Called from run_briefing() in main()
    # Runs only on first launch of the day (gated by last_briefing_date)
    
    # Section 1: Weather (capped 400 chars)
    SearchManager.answer_with_realtime("weather today Ahmedabad")
    
    # Section 2: News (capped 500 chars)
    SearchManager.answer_with_realtime("latest news India today")
    
    # Section 3: Trending (capped 300 chars)
    SearchManager.answer_with_realtime("trending topics India today")
    
    # Each section: try/except, INSUFFICIENT_DATA check, fallback message

# After daily_briefing() returns, run_briefing() calls:
TaskReminder.announce_pending_tasks(memory)
    # → get_pending_tasks(): completed=false AND date <= today
    # → sorted oldest-first
    # → silent if empty
    # → prints numbered list, [overdue] marker in orange for past dates
```

---

## TaskReminder

```python
# Storage: memory.json → "tasks" list (reuses JarvisMemory.save_memory())
# No separate file, no separate scheduler, no background thread

# Task schema
{
    "id": int,           # auto-increment (max existing + 1)
    "text": str,         # task description
    "date": "YYYY-MM-DD",
    "completed": bool,
    "created_at": "YYYY-MM-DD HH:MM:SS"
}

# Date parsing (no external libraries)
TaskReminder.parse_date("today")        → BehaviorTracker.get_today_date()
TaskReminder.parse_date("tomorrow")     → today + timedelta(days=1)
TaskReminder.parse_date("09-05-2026")   → "2026-05-09"  (DD-MM-YYYY)
TaskReminder.parse_date("2026-05-09")   → "2026-05-09"  (already normalized)

# Rollover: implicit — no duplication, no separate job
# get_pending_tasks() returns all tasks where:
#   task["completed"] == False AND task["date"] <= today
# sorted: oldest date first, then by id within same date

# Confirmation state (same pattern as WhatsAppIntelligence._pending_reply)
JarvisEngine._pending_task_delete = {"id": int, "text": str}
# Cleared by: yes → delete, no → keep, any other input → clear without action
```

---

## WhatsAppMessenger

```python
# Timing constants
T_PAGE_LOAD    = 10s   # fresh WA Web load
T_SEARCH_LOAD  = 3.0s  # search results
T_CHAT_OPEN    = 3.5s  # chat panel render
T_AFTER_CLICK  = 0.5s  # after message box click
T_PASTE_SETTLE = 0.4s  # after Ctrl+V
T_SEND_CONFIRM = 1.5s  # after Enter

# Verification
# Chrome window title: "<contact> - WhatsApp"
# difflib similarity ≥ 55% required
# Abort if mismatch — never send to wrong contact

# Message box focus
# Coordinate-based click (only reliable method for contenteditable div)
# x = win_left + 70% of win_width
# y = win_top  + 92% of win_height
```

---

## RoutineEngine Storage

```json
{
  "work mode": {
    "name": "work mode",
    "display_name": "Work Mode",
    "steps": [
      {"cmd": "open brave", "delay": 1},
      {"cmd": "play lofi hip hop", "delay": 1}
    ],
    "created": "2026-05-04T14:00:00",
    "modified": "2026-05-04T14:00:00"
  }
}
```

Fuzzy matching threshold: 60% for routine names, 40% for step text.

---

## SchedulerEngine

```python
# Task naming: JARVIS_ + first 40 chars of command (spaces → underscores)
# Schedule types:
#   days=None          → /sc once
#   day_keyword=daily  → /sc daily
#   days=MON,TUE,...   → /sc weekly /d <days>

# Execution:
# python jarvis.py --run "<command>"
# Voice disabled in --run mode
```

---

## RateLimiter

```python
# Limits: RPM=30, TPM=12000, RPD=1000, TPD=100000
# Token estimation: len(text.split()) * 1.5 + 300
# Daily reset: checks last_reset_date on every call
# Fallback: Ollama TinyLlama on limit hit
```

---

## LocalAppCache

```python
# Scans at startup in background thread
# Paths: Program Files, Program Files (x86), AppData Start Menu,
#        ProgramData Start Menu, LocalAppData Programs, WindowsApps
# Skips: resources, locales, assets, cache, logs, crashpad, etc.
# Fuzzy match: cutoff=0.85 + substring guard
# APP_ALIASES: "word" → "winword", "vs code" → "code", etc.
```

---

## FileOpener

```python
# Scans at startup in background thread
# User dirs: Desktop, Documents, Downloads, Pictures, Videos, Music, Home
# Drives: all available (C:, D:, ...) — root level only, then user folders
# Max depth: 5 (user dirs), 3 (drive roots)
# Excludes: Windows, Program Files, $Recycle.Bin, hidden dirs, .exe/.dll/.sys
# Cache: filename_lower → [(full_path, mtime), ...]
# Fuzzy threshold: 60% similarity
# Recency: most recently modified file wins on ties
```

---

## JarvisHUD

External module (`jarvis_hud.py`). Floating status overlay used during query automation.

```python
shared_hud = JarvisHUD()  # module-level singleton

shared_hud.show(query, platforms)
shared_hud.update_status("SCANNING", "#ffaa00")
shared_hud.set_progress(50)
shared_hud.update_platforms(["Google News", "YouTube"])
shared_hud.update_answer(ai_answer)
shared_hud.close(delay=3.0)
```

---

## Logging (logs.json)

All actions logged with timestamp. Capped at 100 entries (oldest removed).

```json
{
  "command": "play halka halka",
  "intent": "play_song",
  "song": "halka halka",
  "platform": "youtube",
  "browser": "brave",
  "success": true,
  "timestamp": "2026-05-04 14:32:11"
}
```

---

## VisionAgent (FRIDAY)

```python
# Activation — Layer -0 in JarvisEngine.handle_command()
# Lazy-initialised on first "friday ..." command

_VISION_PREFIXES = ("vision ", "vision,", "friday ", "friday,")
_VISION_EXACT    = ("vision", "friday")

# sys.path fix so imports resolve from project root
_vision_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vision")
sys.path.insert(0, _vision_dir)
from vision.agent import VisionAgent

self._vision_agent = VisionAgent(voice_enabled=False)
self._vision_agent.start()   # starts ScreenMonitor background thread
self._vision_agent.run_task(task)
```

### Task Loop

```python
# VisionAgent.run_task(task)
# Runs up to Config.MAX_TASK_STEPS (default: 20) iterations

while step < Config.MAX_TASK_STEPS:
    shared_hud.hide_for_screenshot()
    screenshot_b64 = monitor.get_latest()   # 1s-cached frame
    shared_hud.restore_after_screenshot()

    decision = brain.plan_next_action(task, screenshot_b64, step, history)
    # decision = { observation, reasoning, action, params }

    if action == "click_element":
        result = _two_pass_click(params)    # DPI-aware precise click
    elif action == "close_tab":
        result = executor.execute(action, params)
        if result.startswith("FIND_AND_CLOSE_TAB:"):
            result = _find_and_close_tab(tab_name)
    else:
        result = executor.execute(action, params)

    if result.startswith("DONE:"): break
    if result.startswith("FAILED:"): break

    # type() verification pass
    if action == "type":
        verify_screenshot = monitor.get_latest()
        verify_decision = brain.plan_next_action("VERIFY: ...", ...)
        # execute fix if AI wants one

    shared_hud.set_progress(int(step / MAX_TASK_STEPS * 90))
    time.sleep(Config.SCREEN_CAPTURE_INTERVAL)
```

### Two-Pass Click

```python
# _two_pass_click(params)
# Pass 1: fresh grid screenshot (50px intervals, yellow labels, cursor label)
grid_b64, actual_w, actual_h = monitor.get_latest_with_grid()

# Pass 2: AI reads grid to find element center
result = brain.find_element(grid_b64, description)
# result = { found: bool, x: int, y: int, description: str }

# DPI conversion: physical pixels → logical pixels
dpi_scale = GetDeviceCaps(LOGPIXELSX) / 96.0   # e.g. 1.25 at 125% scaling
log_x = int(phys_x / dpi_scale)
log_y = int(phys_y / dpi_scale)

# Smooth move then click
pyautogui.moveTo(log_x, log_y, duration=0.4)
time.sleep(0.15)
pyautogui.click(log_x, log_y)
```

### Grid Overlay (get_latest_with_grid)

```python
# Always a fresh live capture — never uses the 1s-cached frame
# Grid: 50px minor lines, 200px major lines
# Labels: yellow text with black shadow, shown at every 100px
# Cursor: cyan crosshair + "CURSOR(x,y)" label
# JPEG quality: 88 (higher than regular captures for label readability)
# Max width: 1280px (scaled down if screen is wider)
```

### Voice Bridge

```python
# FRIDAY uses JARVIS's own voice — no second TTS engine

def _jarvis_speak(text, blocking=True):
    import jarvis as _j
    if blocking: _j.speak(text)
    else: threading.Thread(target=_j.speak, args=(text,), daemon=True).start()

def _jarvis_listen():
    import jarvis as _j
    return _j.VoiceManager.capture_voice_input()
```

### HUD Bridge

```python
# FRIDAY updates the shared JarvisHUD (arc reactor widget)
# No second HUD window — same instance as JARVIS

_STATE_COLORS = {
    "idle": "#00d4ff", "busy": "#ffaa00",
    "done": "#00ff99", "error": "#ff4444", "listening": "#00aaff"
}

_hud_activate(task)   → shared_hud.activate(query=f"FRIDAY: {task}", platforms=[])
_hud_status(text, state) → shared_hud.update_status(text[:30], color)
_hud_done(message)    → shared_hud.update_answer(msg) + set_progress(100) + close(4s)
_hud_hide()           → shared_hud.hide_for_screenshot()
_hud_restore()        → shared_hud.restore_after_screenshot()
```

### Config (vision/vision/config.py)

```python
# Loads root .env first, falls back to vision/.env (standalone mode)
_root_env = project_root / ".env"
_vision_env = vision_dir / ".env"
if _root_env.exists(): load_dotenv(_root_env)
elif _vision_env.exists(): load_dotenv(_vision_env)

Config.GROQ_API_KEY          # required
Config.GROQ_VISION_MODEL     # default: meta-llama/llama-4-scout-17b-16e-instruct
Config.GROQ_BRAIN_MODEL      # default: llama-3.3-70b-versatile
Config.SCREEN_CAPTURE_INTERVAL  # default: 0.8s
Config.MONITOR_INTERVAL      # default: 1.0s
Config.MAX_TASK_STEPS        # default: 20
```

---

**Last updated:** 2026-05-08
