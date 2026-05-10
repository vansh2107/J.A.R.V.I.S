# Voice Input

JARVIS supports voice commands from two entry points — the terminal (Ctrl+L) and the HUD microphone button — both powered by the same shared engine.

---

## Entry Points

| Entry point | How to trigger | Behaviour |
|---|---|---|
| **Terminal** | Type `voice` + Enter, or press `Ctrl+L` | Captures speech, puts text in input buffer — user presses Enter to confirm |
| **HUD mic button** | Click the 🎤 button | Captures speech, auto-submits instantly — no confirmation step |

---

## VoiceInputManager

`modules/voice_input.py` contains a singleton `VoiceInputManager` used by both entry points. This avoids duplicating STT logic.

```python
from modules.voice_input import voice_manager, MicState

# Non-blocking (HUD mode)
voice_manager.capture(
    on_result=lambda text: submit_command(text),
    on_error=lambda msg: show_error(msg),
    auto_submit=True,
)

# Blocking (terminal mode)
text = voice_manager.capture_blocking()
if text:
    input_buffer = text
```

### States

```
IDLE → ADJUSTING → LISTENING → PROCESSING → IDLE
                                          → ERROR
```

| State | Meaning |
|---|---|
| `IDLE` | No active session |
| `ADJUSTING` | Calibrating for ambient noise (0.6 s) |
| `LISTENING` | Microphone open, waiting for speech (up to 6 s) |
| `PROCESSING` | Sending audio to Google STT |
| `ERROR` | Recognition failed |

### Spam prevention

Only one recording session can run at a time. If the mic button is clicked while a session is active, the click is ignored.

---

## Recognition Engine

Uses `speech_recognition` with Google STT (`recognize_google`). Requires:

```
pip install SpeechRecognition PyAudio
```

Settings:
- `energy_threshold = 300`
- `dynamic_energy_threshold = True`
- Listen timeout: 6 seconds
- Phrase time limit: 10 seconds

---

## HUD Visual Feedback

While listening, the HUD mic button and command input field give live feedback:

| Phase | Mic button | Input field |
|---|---|---|
| Adjusting | Slightly brighter | Normal |
| Listening | Green pulsing rings | Border turns green, shows "Listening..." |
| Processing | Gold spinning arc | Border turns gold, shows "Processing..." |
| Error | Red X overlay | Shows "Voice input failed" for 2 s |
| Success | Returns to idle | Shows recognised text briefly, then submits |

---

## Terminal Behaviour

```
> voice
JARVIS: Adjusting for background noise...
JARVIS: Listening... (Speak now)
JARVIS: Processing...
[recognised text appears in input buffer]
INPUT > open spotify    ← user can edit before pressing Enter
```

Or with Ctrl+L — same flow, text replaces whatever was in the buffer.

---

## Implementation

| File | Role |
|---|---|
| `modules/voice_input.py` | `VoiceInputManager` singleton |
| `jarvis_hud.py` | `_on_mic_click()`, `_draw_mic_button()`, state callback |
| `jarvis.py` | `live_input()` — Ctrl+L and `voice` command use `voice_manager.capture_blocking()` |
