# FRIDAY — Vision & Screen Automation

FRIDAY is JARVIS's screen automation agent. It watches your screen in real-time, understands what it sees using a vision AI model, and executes precise mouse and keyboard actions to complete tasks on your behalf.

Activate it by prefixing any command with **`friday`**.

---

## How It Works

```
friday open word and type hello world
    ↓
VisionAgent.run_task("open word and type hello world")
    ↓
ScreenMonitor captures live screenshot (1/sec background thread)
    ↓
AIBrain.plan_next_action(task, screenshot, step, history)
  → Groq vision model analyzes screenshot
  → Returns: { observation, reasoning, action, params }
    ↓
ActionExecutor.execute(action, params)
  → DPI-aware coordinate conversion
  → Smooth mouse move → click
    ↓
Repeat until done() or max steps reached
```

---

## Usage

```
friday <task>
```

Any command that starts with `friday` is routed directly to the vision agent. Normal JARVIS logic is bypassed entirely.

```
INPUT > friday open notepad and type hello
INPUT > friday open word and create a blank document
INPUT > friday close the spotify tab
INPUT > friday open youtube and search for lofi music
INPUT > friday what's on screen
INPUT > friday translate this
INPUT > friday describe the screen
INPUT > friday open brave and go to github.com
```

Saying `friday` alone prompts FRIDAY to ask what to do:

```
INPUT > friday
JARVIS: FRIDAY is online. What should I do, Boss?
```

---

## Analysis Commands

These phrases trigger screen analysis instead of task execution:

| Phrase | What it does |
|--------|-------------|
| `friday what's on screen` | Describe everything visible |
| `friday what do you see` | Same as above |
| `friday describe the screen` | Full screen description |
| `friday translate this` | Translate text visible on screen |
| `friday translate the screen` | Same as above |
| `friday read this` | Read text visible on screen |
| `friday read the screen` | Same as above |
| `friday summarize this` | Summarize screen content |
| `friday summarize the screen` | Same as above |

---

## Available Actions

FRIDAY can execute any of these actions autonomously:

| Action | Description |
|--------|-------------|
| `open_app(name)` | Launch an app: word, excel, notepad, spotify, cmd, kiro, vscode |
| `open_url(url, browser)` | Open a URL in Brave (default) or another browser |
| `click_element(description)` | Precise click by visual description — uses two-pass grid locate |
| `click(x, y)` | Raw physical pixel click |
| `right_click(x, y)` | Right click at coordinates |
| `double_click(x, y)` | Double click at coordinates |
| `type(text)` | Type text into the focused field |
| `press(key)` | Key press: `enter`, `tab`, `ctrl+s`, `alt+f4`, etc. |
| `move(x, y)` | Move mouse without clicking |
| `scroll(x, y, direction, amount)` | Scroll up or down |
| `close_tab(tab_name)` | Close a browser tab by name |
| `close_tab({})` | Close the currently active tab |
| `close_app(name)` | Force-close an application via taskkill |
| `close_window({})` | Close the active window with Alt+F4 |
| `switch_tab(index)` | Switch to browser tab by number (1-based) |
| `switch_tab(direction)` | Switch to next or previous tab |
| `wait(seconds)` | Pause up to 10 seconds |
| `screenshot()` | Take a fresh screenshot to verify state |
| `done(message)` | Signal task complete (only after visual confirmation) |
| `failed(reason)` | Signal task cannot be completed |

---

## Precise Clicking — Two-Pass System

FRIDAY uses a two-pass approach for `click_element()` to avoid misclicks:

**Pass 1 — Grid capture:**
A fresh live screenshot is taken with a dense coordinate grid overlaid:
- Red grid lines every 50px (minor) and 200px (major)
- Yellow labels showing physical pixel coordinates
- `CURSOR(x,y)` label showing exact current mouse position
- Cyan crosshair marking the cursor

**Pass 2 — AI locates element:**
The vision model reads the grid labels to find the element's center coordinates. It returns physical pixel values directly from the grid.

**DPI conversion:**
Physical pixels (from mss screen capture) are converted to logical pixels (used by pyautogui) using the Windows DPI scaling factor:

```
logical_x = physical_x / dpi_scale
logical_y = physical_y / dpi_scale
```

Where `dpi_scale = GetDeviceCaps(LOGPIXELSX) / 96.0`  
(e.g. 125% display scaling → dpi_scale = 1.25)

**Smooth movement:**
Mouse moves to the target with `duration=0.4` before clicking, so Windows can track the cursor correctly and the click lands precisely.

---

## HUD Integration

FRIDAY uses the same JarvisHUD (arc reactor widget) as JARVIS — no second overlay window.

| Event | HUD behaviour |
|-------|--------------|
| Task starts | Expands to active state, shows `FRIDAY: <task>` |
| Each step | Progress bar advances (0–90%) |
| Screenshot capture | HUD hides briefly, restores after capture |
| Task done | Shows result text, progress 100%, collapses after 4s |
| Task failed | Status badge turns red |

---

## Voice

FRIDAY uses JARVIS's own voice system:
- **TTS:** Windows SAPI via PowerShell — same voice as JARVIS
- **STT:** `VoiceManager.capture_voice_input()` — same as JARVIS

FRIDAY speaks on task start (`"On it."`), on completion, and on failure.

---

## Screen Monitor

A background thread captures the screen every second continuously:

```python
ScreenMonitor(interval=Config.MONITOR_INTERVAL)  # default: 1.0s
```

- Runs from the moment FRIDAY is first activated
- Each capture is resized to max 1280px wide for faster API transmission
- Cursor crosshair is drawn on every frame
- Latest frame is available instantly via `monitor.get_latest()`
- `get_latest_with_grid()` always does a fresh live capture (not cached)

---

## Session Memory

FRIDAY remembers what it has done within a session. The last 10 completed task results are included as context for every new task, so it knows what's already open on screen.

```
[TASK: open word] → Done: Opened Microsoft Word
[TASK: click blank document] → Done: Clicked 'Blank document' at (320, 210)
```

This context is passed to the AI on every step so it never loses track of what happened before.

---

## Configuration

All FRIDAY settings are in the root `.env` file:

```bash
# Required
GROQ_API_KEY=gsk_...                              # Groq API key
GROQ_VISION_MODEL=meta-llama/llama-4-scout-17b-16e-instruct  # Vision model
GROQ_BRAIN_MODEL=llama-3.3-70b-versatile          # Brain model (unused currently)

# Behaviour
SCREEN_CAPTURE_INTERVAL=0.8   # Seconds to wait between task steps
MONITOR_INTERVAL=1.0          # Background capture interval (seconds)
MAX_TASK_STEPS=20             # Max steps before giving up
VOICE_ENABLED=true            # Enable/disable voice output
WAKE_WORD=friday              # Prefix word (informational only)
```

---

## File Structure

```
vision/
    ├── __init__.py      # Package exports: VisionAgent, Config, ScreenMonitor
    ├── agent.py         # Main orchestrator — task loop, HUD, click logic
    ├── ai_brain.py      # Groq vision + planning — PLANNER_SYSTEM_PROMPT, FIND_ELEMENT_PROMPT
    ├── actions.py       # Action executor — mouse, keyboard, apps, browser
    ├── config.py        # Config loader — reads root .env, falls back to vision/.env
    ├── monitor.py       # Background screen capture thread
    └── screen.py        # Screenshot capture + grid overlay + cursor drawing
```

---

## Integration with JARVIS

FRIDAY is lazy-initialised — the `VisionAgent` is only created on the first `friday` command, not at startup.

```python
# In JarvisEngine.handle_command() — Layer -0 (absolute first check)
if cmd_lower.startswith("friday "):
    task = command[len("friday "):].strip()
    if self._vision_agent is None:
        # Add vision/ to sys.path so imports resolve from project root
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "vision"))
        from vision.agent import VisionAgent
        self._vision_agent = VisionAgent(voice_enabled=False)
        self._vision_agent.start()
    self._vision_agent.run_task(task)
```

The vision agent is reused across commands in the same session — the screen monitor keeps running and session history is preserved.

---

## Microsoft Word — Special Handling

Word has specific rules built into the AI system prompt because it shows a start screen (not a blank document) when it opens:

1. `open_app("word")` — launches Word
2. `screenshot()` — confirms it loaded
3. `click_element("Blank document template — first white rectangle in template grid")` — clicks the blank document tile
4. `screenshot()` — confirms blank page is open
5. `type(text)` — only after blank page is confirmed

---

## Troubleshooting

**FRIDAY misclicks or clicks in the wrong place**
- Check your Windows display scaling: Settings → Display → Scale
- The DPI conversion handles 100%, 125%, 150%, 175%, 200%
- If still off, try `friday take screenshot` to see what FRIDAY sees

**FRIDAY says "Element not found"**
- The element may be off-screen — scroll or resize the window first
- Try a more specific description: `click_element("blue Submit button in the bottom-right")`

**FRIDAY times out (reaches max steps)**
- Increase `MAX_TASK_STEPS` in `.env` for complex tasks
- Break the task into smaller steps: `friday open word` then `friday create blank document`

**GROQ_API_KEY not set error**
- Add `GROQ_API_KEY=gsk_...` to your root `.env` file
- Get a free key at [console.groq.com](https://console.groq.com)

---

## See Also

- [Architecture](ARCHITECTURE.md) — FRIDAY in the component map and data flows
- [Implementation](IMPLEMENTATION.md) — Technical details
- [Command Priority](COMMAND_PRIORITY.md) — Layer -0 intercept
- [Screenshot](SCREENSHOT.md) — Regular screenshot (no FRIDAY needed)

---

**Last updated:** 2026-05-08
