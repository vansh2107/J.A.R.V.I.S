# JARVIS HUD

The HUD (Heads-Up Display) is a persistent, always-on-top overlay widget anchored to the screen. It shows system stats, the current JARVIS state, and provides a command input field with a built-in microphone button.

---

## Layout

```
┌─────────────────────────────────────────┐
│  ⠿  DRAG                                │  ← drag handle (30 px)
├─────────────────────────────────────────┤
│  JARVIS                    20:09:56     │  ← header
│                        ● STANDBY        │  ← status badge
│                                         │
│           [Arc Reactor Animation]       │  ← reactor (fixed position)
│                                         │
│  ─────────────────────────────────────  │  ← stats separator
│   CPU        GPU        BAT             │
│   34%        0%         57% ⚡          │  ← stats bar (always visible)
│   ████░░░   ░░░░░░░   ████████         │  ← fill bars
│  ─────────────────────────────────────  │
│                                         │
│  [active content area — query/answer]   │  ← transient layer (active only)
│                                         │
│  PROGRESS: 72%  ████████░░░░           │  ← progress bar (active only)
│                          STARK TECH v7  │  ← footer
├─────────────────────────────────────────┤
│  ENTER COMMAND...              [🎤]     │  ← command input + mic button
└─────────────────────────────────────────┘
```

**Idle size:** 420 × 260 px  
**Active size:** 420 × 500 px (smooth animated expansion)

---

## State Machine

The HUD has 6 states that control the status badge, status colour, and reactor animation speed:

| State | Label | Colour | Radar speed |
|---|---|---|---|
| `IDLE` | STANDBY | Cyan | 1× |
| `LISTENING` | LISTENING | Green | 1.4× |
| `THINKING` | THINKING | Gold | 2× |
| `EXECUTING` | EXECUTING | Gold | 2.5× |
| `SUCCESS` | COMPLETE | Green | 1.2× |
| `ERROR` | ERROR | Red | 1.2× |

### Automatic transitions

```
User submits command
    → LISTENING (immediately)
    → THINKING  (when AI routing starts)
    → SUCCESS   (after command completes) → flash "✓ TASK COMPLETE" → IDLE after 2 s
    → ERROR     (on failure)             → flash "✗ TASK FAILED"  → IDLE after 3 s
```

The HUD always returns to IDLE automatically. It never stays stuck in an active state.

### Transient vs persistent layers

**Persistent** (always visible, never cleared):
- Arc reactor animation
- Clock
- Status badge
- CPU / GPU / Battery stats bar
- Command input

**Transient** (cleared on reset to IDLE):
- Query text
- Platform list
- Answer text
- Progress bar
- Flash text

---

## System Stats Bar

Always visible below the reactor. Updates every 2 seconds from a background thread.

| Stat | Source | Colour logic |
|---|---|---|
| CPU | `psutil.cpu_percent()` | Green → Gold → Red as load increases |
| GPU | `nvidia-smi` → OpenHardwareMonitor WMI fallback | Same |
| BAT | `psutil.sensors_battery()` | Red when low → Green when full; ⚡ when charging |

---

## Microphone Button

A 38 × 34 px canvas button on the right side of the command input bar.

### States

| State | Visual |
|---|---|
| Idle | Dim cyan ring + mic icon |
| Adjusting | Slightly brighter, calibrating noise |
| Listening | Green pulsing glow rings, entry border turns green, shows "Listening..." |
| Processing | Gold spinning arc, entry border turns gold, shows "Processing..." |
| Error | Red X overlay, shows "Voice input failed" for 2 s |

### Flow

```
Click mic button
    → VoiceInputManager.capture() starts in background thread
    → Adjusting noise (0.6 s)
    → Listening (up to 6 s)
    → Processing (Google STT)
    → Recognised text appears in input field briefly
    → Auto-submitted instantly (no Enter needed, no confirmation)
```

This is different from terminal Ctrl+L, which puts the text in the input buffer for manual confirmation.

---

## Command Input

Type a command and press **Enter** to submit. The HUD transitions to `LISTENING` state immediately, dispatches the command to `JarvisEngine.handle_command()` in a background thread, and auto-resets to IDLE after 4 seconds if nothing else resets it first.

**Keyboard shortcut (terminal):** `Ctrl+L` — same voice engine, terminal confirmation flow.

---

## Dragging

Click and drag the **DRAG** handle at the top to reposition the HUD anywhere on screen. Position is saved to `logs/hud_position.json` and restored on next launch.

---

## API

```python
from jarvis_hud import JarvisHUD

hud = JarvisHUD()
hud.show_persistent()                    # start once at boot
hud.set_command_callback(fn)             # fn(text) called on submit

# State machine
hud.set_state(HUDState.THINKING)
hud.mark_success()                       # → SUCCESS → auto IDLE
hud.mark_error()                         # → ERROR   → auto IDLE
hud.reset_to_idle()                      # immediate reset

# Transient content
hud.activate(query="open spotify")       # expand + set THINKING
hud.update_answer("Opening Spotify...")
hud.set_progress(75)
hud.update_platforms(["Spotify", "YouTube"])
hud.close(delay=3.0)                     # reset after delay

# Screenshot safety
hud.hide_for_screenshot()
hud.restore_after_screenshot()
```

---

## Implementation

| File | Role |
|---|---|
| `jarvis_hud.py` | Full HUD implementation |
| `modules/voice_input.py` | `VoiceInputManager` singleton used by mic button and Ctrl+L |
| `logs/hud_position.json` | Persisted window position |
