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

## 🤖 Multi-Agent Integration

Voice and Rate Limiting are now managed by the **ReasoningAgent**, **SearchAgent**, and **ProactiveAgent**.

- **ReasoningAgent**: Estimates token usage before sending a prompt to the AI provider.
- **SearchAgent**: Handles fallback logic between primary AI (Groq/xAI) and local AI (Ollama) upon rate limit exhaustion.
- **ProactiveAgent**: Gathers behavioral data to trigger `JarvisLearner` adaptive updates.
- **ActionAgent**: Executes the `mute`/`unmute` system commands.

---

## Storage & Implementation

- **Logic**: `modules/voice.py` and `agents/search_agent.py` (for rate limits).
- **Limits**: Stored and tracked in `memory.json`.
- **Agent**: `agents/search_agent.py`

---

## Configuration

Rate limits (RPM, TPM, RPD, TPD) and token estimation multipliers are managed in `modules/search.py`.

---

**See also:**
- [Architecture](ARCHITECTURE.md) — Fallback chain and provider auto-detection
- [Behavior Tracking](BEHAVIOR_TRACKING.md) — Learning and preference storage
