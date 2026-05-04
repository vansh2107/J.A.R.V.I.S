# Voice System & Rate Limiting

---

## Voice Output (Text-to-Speech)

JARVIS speaks every response aloud using Windows SAPI via PowerShell. Speech is sequential — one response finishes before the next begins.

### Commands

| Command | Action |
|---------|--------|
| `mute` / `mute voice` / `silence` | Stop all speech output instantly |
| `unmute` / `unmute voice` / `speak` | Restore speech output |

### How It Works

```python
speak(text)
# → Strips ANSI color codes
# → Caps at 1500 characters
# → Escapes quotes for PowerShell safety
# → Spawns PowerShell SpeechSynthesizer in background thread
# → Sequential: acquires _speech_lock before starting
# → 0.5s pause after each utterance
```

**Speech rate:** 4 (fast, natural for assistant use)  
**Engine:** `System.Speech.Synthesis.SpeechSynthesizer` (Windows built-in, no install needed)

### Mute Behaviour

`mute_voice()` does three things atomically:
1. Sets `_tts_state["enabled"] = False`
2. Terminates the active PowerShell speech process immediately
3. Releases `_speech_lock` if held (prevents deadlock)

This means speech stops mid-sentence — no waiting for the current utterance to finish.

### jarvis_say()

All JARVIS output goes through a single entry point:

```python
jarvis_say(text, color="")
# → Prints: "JARVIS: <colored text>"
# → Calls speak(text) for voice output
```

---

## Voice Input (Speech-to-Text)

JARVIS can accept spoken commands via microphone.

### Activation

| Method | How |
|--------|-----|
| Type `voice` at the prompt | Switches to listening mode |
| Press `Ctrl+L` | Activates listening inline |

### Flow

```
User types "voice" or presses Ctrl+L
    ↓
VoiceManager.capture_voice_input()
    ↓
Adjusts for ambient noise (0.8s)
    ↓
Listens (5s timeout, 8s phrase limit)
    ↓
Google Speech Recognition → text
    ↓
Text pre-filled in input — user can edit before pressing Enter
```

**Library required:** `SpeechRecognition` + `PyAudio`
```bash
pip install SpeechRecognition PyAudio
```

### Error Handling

| Error | Message |
|-------|---------|
| No microphone | "Microphone error: PyAudio not installed or no mic found." |
| Timeout | "Listening timed out." |
| Unclear audio | "Could not understand, try again" |

---

## Rate Limiting

JARVIS enforces Groq Free Plan limits to prevent API errors.

### Limits Enforced

| Limit | Value | Type |
|-------|-------|------|
| RPM | 30 requests/minute | Per-minute |
| TPM | 12,000 tokens/minute | Per-minute |
| RPD | 1,000 requests/day | Daily |
| TPD | 100,000 tokens/day | Daily |

### Behaviour When Limit Hit

1. JARVIS logs a warning
2. Falls back to **local Ollama** (TinyLlama at `localhost:11434`) if available
3. If Ollama also unavailable, returns a clean error message

### Daily Reset

Limits reset automatically at midnight. The reset date is stored in `memory.json`:

```json
{
  "daily_requests": 47,
  "daily_tokens": 18420,
  "last_reset_date": "2026-05-04"
}
```

On first request of a new day, counters reset to zero.

### Token Estimation

Before each AI call, JARVIS estimates token usage:
```python
estimated = int(len(text.split()) * 1.5) + 300  # words × 1.5 + system prompt
```

If the estimate would exceed limits, the call is skipped before it's made.

---

## JarvisLearner (Adaptive Learning)

After every 1-in-3 manual commands, JARVIS analyzes recent logs and updates preferences automatically.

### Rules

**Rule 1 — Browser preference:**  
If the last 5 browser-related actions all used the same browser, JARVIS updates `memory.last_browser` to that browser and announces the change.

**Rule 2 — Platform preference:**  
If one music platform dominates recent history, JARVIS updates `memory.last_platform`.

```
JARVIS: Learning: Setting preferred browser to Brave.
JARVIS: Learning: Adapting preferred platform to Spotify.
```

### Trigger

```python
if random.randint(1, 3) == 1:
    JarvisLearner.update_preferences_from_logs(self.memory)
```

Runs after manual commands only — not after AI-routed commands or queries.

---

## resolve_browser() Rule

All browser selection in JARVIS goes through a single function:

```python
resolve_browser(intent: str, entities: dict) -> str
```

| Condition | Browser |
|-----------|---------|
| `entities["browser"]` is set | Use that browser |
| `intent == "play_song"` | **Brave** (music-only rule) |
| Everything else | **Chrome** (default) |

This rule is applied in:
- Manual `play` handler
- AI `play_song` handler  
- `QueryAutomation.execute_automation()` browser selection

---

**See also:**
- [Architecture](ARCHITECTURE.md) — AI routing and fallback chain
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — Memory and preference storage
