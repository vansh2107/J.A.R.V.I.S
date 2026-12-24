# J.A.R.V.I.S. Cognitive Ecosystem

> **J**ust **A** **R**ather **V**ersatile **I**nterface **S**ystem

A hybrid AI assistant for Windows that runs fast commands locally and routes
open-ended requests to a language model — with a local model fallback so it
keeps working when a cloud API is unreachable or rate-limited.

> **Status:** a working prototype, developed solo. The subsystems described
> below are implemented and run on Windows, but the project is not hardened
> for unattended or production use. Section [Status and limitations](#status-and-limitations)
> is explicit about what is and is not finished.

---

## Table of Contents

- [Why](#why)
- [How it works](#how-it-works)
- [Features](#features)
- [Installation](#installation)
- [Running it](#running-it)
- [Phone integration (FRIDAY)](#phone-integration-friday)
- [Configuration](#configuration)
- [Project architecture](#project-architecture)
- [Tests and CI](#tests-and-ci)
- [Privacy](#privacy)
- [Status and limitations](#status-and-limitations)
- [Documentation](#documentation)

---

## Why

Every request routed through an LLM is slow and costs money. Every request
routed through a script has to be one someone anticipated. J.A.R.V.I.S. keeps
both paths and decides per request:

- **Deterministic commands** — open an app, pause playback, check the time —
  execute natively against the OS, with no model in the loop.
- **Open-ended requests** — "what's the weather in Tokyo", "summarise this
  screen" — are routed to Groq (or xAI).
- **When the cloud is unavailable**, a local Ollama model takes over, and
  deterministic commands keep working regardless.

The routing decision is the point. A command like "mute volume" should not
wait on a network round trip, and it should still work on a plane.

---

## How it works

```
  Input (CLI / voice)
          │
          ▼
   ┌──────────────┐
   │  Intent      │  deterministic?  ──────────────►  OS action (local, instant)
   │  Router      │
   └──────┬───────┘
          │ needs understanding
          ▼
   ┌──────────────┐   fails / offline
   │  Cloud LLM   │ ──────────────►  ┌──────────────┐
   │ (Groq / xAI) │                  │  Local model │
   └──────────────┘                  │  (Ollama)    │
                                     └──────────────┘
```

Subsystems do not call each other directly. They publish and subscribe on a
shared `EventBus` with priority-tiered queues, so perception, memory, and
automation can evolve independently of the command path.

---

## Features

- **Hybrid execution** — deterministic commands run locally and instantly;
  open-ended queries go to a cloud model, with a local fallback.
- **Ambient presence** — desktop telemetry and mobile heartbeats are
  distilled into stable user states such as `CODING`, `MEETING`, or `AWAY`.
- **Operational memory** — application usage and context are recorded over
  time, so recurring habits can be surfaced and acted on.
- **Proactive automation** — multi-step workflows can fire on a temporal or
  habit-based trigger rather than waiting for a command.
- **FRIDAY mobile bridge** — a bidirectional LAN WebSocket link to an Android
  Flutter app: mirror notifications, run phone commands, read messages aloud.
- **VISION perception & automation** — a background screen-monitor plus a
  multimodal AI planner that executes desktop tasks (`vision open spotify`,
  `vision live` real-time mode with mid-task voice corrections), gated by
  the same tiered sandbox authorization as core actions.
- **Self-healing** — a `HealthManager` with circuit breakers and exponential
  backoff recovers failed WebSocket connections and crashed modules.
- **Operational HUD** — a FastAPI dashboard showing live event streams, health
  badges, automation traces, and presence state.
- **Conversation console** (`/dashboard/chat`) — a focused web chat that shows
  only your inputs and JARVIS's replies (never the internal logs), with browser
  text-to-speech, a "JARVIS is typing…" indicator, a VOICE toggle button for
  hands-free talk, and an online status. The terminal stays for logs; set
  `JARVIS_TERMINAL_ECHO=1` to mirror the conversation back to it.
- **Voice toggle** — one shared listening session driven from both the HUD mic
  button and the dashboard VOICE button: click once to keep talking, click
  again to stop. Recognised phrases execute like typed commands, and the mic
  pauses while JARVIS is speaking so it never hears itself.
- **Multi-provider AI routing** — NVIDIA (default) → Groq → xAI, with automatic
  failover and per-provider cooldowns on rate limits, outages, and degraded
  function responses.
- **Google Workspace integrations** — Gmail, Calendar, Contacts, Docs, Drive,
  Sheets, Tasks and YouTube, exposed as commands and folded into the startup
  briefing (see `integrations/google/`).
- **Anticipation** — proactive calendar reminders, new-mail and due-task
  nudges, low-disk and rain warnings; medium alerts are batched during deep
  focus and replayed afterwards, and the ignore/accept history persists so
  noisy alerts self-throttle.
- **Contextual dialogue** — short-term conversational context, so
  "What's the weather in Tokyo?" → "What time is it there?" resolves.
- **Natural-language command rescue** — an offline classifier
  (`cognition/command_intent.py`) double-checks the AI router: if the model
  answers a command-shaped request with chat (degraded, rate-limited, or just
  wrong), the command is reclassified and executed anyway — media, volume,
  lock, screenshot, translate, WhatsApp, apps, and Google actions alike.
- **Natural-language Google actions** — "read my emails", "draft a mail to
  Raj about the invoice", "schedule a meeting tomorrow at 3", "add a task":
  handled by a deterministic layer (`integrations/google/commands.py`) with a
  natural datetime parser (`utilities/nl_datetime.py`) and one send
  confirmation before anything leaves.

---

## Installation

J.A.R.V.I.S. targets Windows 10/11 because it depends on native OS
integration (pywin32, WMI, `pycaw`, `pyautogui`, UI Automation). Python 3.10+
is required. **It will not run on Linux or macOS.**

```bash
# 1. Clone the repository
git clone https://github.com/vansh2107/J.A.R.V.I.S.git
cd J.A.R.V.I.S

# 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure your environment
copy .env.example .env
# Add your Groq or xAI API key, and a FRIDAY_SECRET_TOKEN for the mobile bridge.

# 5. Launch
start_jarvis.bat
```

For a local fallback model, install [Ollama](https://ollama.com) and pull a
small model:

```bash
ollama pull tinyllama
```

---

## Running it

| Command | What it does |
|---|---|
| `start_jarvis.bat` | One click: starts the full ecosystem in the terminal and opens the web dashboard |
| `python jarvis.py` | Run the core loop directly (no dashboard auto-open) |

Example commands:

```
$ play faded on brave            → plays immediately, no model call
$ go to vscode                   → switches window
$ pause                          → pauses playback
$ weather in Ahmedabad           → routes to the LLM, returns live data
$ read my emails                 → reads Gmail (natural language)
$ draft a mail to Raj            → composes, confirms, then sends
$ schedule a meeting tomorrow at 3 → creates the calendar event
```

### Voice input

- **HUD**: click the mic button once to toggle continuous listening on; every
  phrase you speak is executed automatically; click again to stop.
- **Dashboard** (`/dashboard/chat`): the VOICE button toggles the same
  session; recognised speech appears in the chat and executes.
- **Terminal**: type `voice` or press `Ctrl+L` for a single utterance.

---

## Phone integration (FRIDAY)

FRIDAY extends J.A.R.V.I.S. to an Android device over the local network.

1. **Enable Developer Mode & Wireless Debugging** on the Android device.
2. **Build the Flutter app**:
   ```bash
   cd FRIDAY/jarvis_mobile
   flutter pub get
   flutter build apk
   flutter install
   ```
3. **Configure the bridge** — launch J.A.R.V.I.S. on the desktop (the boot
   orchestrator starts the `FridayServer`), then open FRIDAY on the phone and
   enter the desktop's LAN IP and the `FRIDAY_SECRET_TOKEN` from your `.env`.
4. **Verify** — a successful `HELLO` handshake logs `PHONE CONNECTED`, after
   which battery telemetry and notifications flow in.

---

## Configuration

Preferences are stored as local JSON rather than in a database.

### Behaviour baselines (`Logs/memory.json`)

```json
{
  "base_start_time": "09:00",
  "base_sleep_time": "23:00"
}
```

These ground the context engine: it can tell whether you are working late or
waking early, and adjust tone and automation triggers accordingly.

### YouTube subscriptions

Channels are tracked through RSS feeds, so no quota-heavy API key is needed.
Resolve a channel's XML ID with:

```bash
python modules/RSSextractor.py
```

Paste a YouTube URL, then add the resolved ID to the memory manifest.

---

## Project architecture

Modules communicate through the `EventBus` rather than importing each other.

```mermaid
graph TD
    subgraph Cognitive Layer
        JARVIS[J.A.R.V.I.S. Core]
        PRES[Presence Engine]
        MEM[Operational Memory]
        AUTO[Automation Planner]
    end

    subgraph Perception Layer
        VIS[VISION Desktop Node]
        FRI[FRIDAY Mobile App]
    end

    subgraph Operational Layer
        BUS[Universal Event Bus]
        HLT[Health & Recovery]
        HUD[Operational Dashboard]
    end

    VIS -->|Telemetry| BUS
    FRI -->|Telemetry| BUS

    BUS --> PRES
    BUS --> MEM
    BUS --> HLT
    BUS --> HUD

    PRES -->|Context State| BUS
    MEM -->|Pattern Weights| BUS
    BUS --> AUTO
    AUTO -->|Dispatch| JARVIS
```

### Runtime lifecycle

1. **Boot orchestration** — `startup_orchestrator.py` loads the system in 10
   stages, binding the event bus, databases, and background WebSockets before
   accepting input.
2. **Telemetry ingestion** — `VISION` reads Windows UI trees, `FRIDAY` streams
   mobile notifications; both publish to the `EventBus`.
3. **Cognitive distillation** — the `PresenceEngine` filters noise into stable
   states, and `OperationalMemory` records them to build habit associations.
4. **Action routing** — the `IntentRouter` decides between a native OS
   action and an LLM call.

---

## Tests and CI

The repository ships an automated test suite covering the parts of the system
that can be exercised without a Windows desktop session:

- **`tests/test_ecosystem_events.py`** — topic normalization. Every subsystem
  publishes and subscribes through `canonical_topic`, so a change there
  silently breaks event delivery across the whole ecosystem.
- **`tests/test_event_bus.py`** — delivery, wildcard subscriptions,
  unsubscribe, legacy callback signatures, priority ordering, correlation and
  replay, and concurrent publishing.
- **`tests/test_sandbox_url.py`** — the browser launch validator: shell
  metacharacters, blocked protocols, encoded payloads, and the ordinary URLs
  that must keep working.
- **`tests/test_sandbox_play_song.py`** — the sandbox `play_song` routing:
  the `platform` parameter survives compilation and reaches the media layer
  for both Spotify and YouTube, and an empty song is refused.
- **`tests/test_dialogue_state.py`** — conversation history bounds, entity
  carry-forward, the task stack, and thread safety.
- **`tests/test_prompt_registry.py`** — template interpolation, the missing
  variable fallback, and token estimation.
- **`tests/test_google_integrations.py`** — the Google integration package:
  scope wiring, cached-token reuse, the facade's error-swallowing, and
  Gmail/Contacts response shaping (services mocked, no live API).
- **`tests/test_whatsapp_routing.py`** — WhatsApp send/reply parsing:
  accepted phrasings, the commands that must *not* be treated as sends, and
  recipient resolution from the last sender.
- **`tests/test_confirm_phrases.py`** — the shared confirmation vocabulary
  and that every channel (action-context, dialogue continuity, WhatsApp)
  agrees on yes/no/send phrases.
- **`tests/test_yes_continuity.py`** — resolvable proposals and the
  anti-hallucination guard: an unresolved "yes" asks for clarification
  rather than reaching the model.
- **`tests/test_conversation_bus.py`** — the dashboard conversation channel:
  publish/subscribe, bounded replay, and safe concurrent publishing.
- **`tests/test_anticipation.py`** — anticipation sources (mocked),
  once-per-item dedupe, focus batching + flush, and persistent learning.
- **`tests/test_automation_confirmation.py`** and
  **`tests/test_sandbox_and_router_fixes.py`** — the workflow yes/no channel,
  sandbox refusal of invalid system actions, the 400-degraded failover, and
  the play intercept.
- **`tests/test_nl_commands.py`** — the natural datetime parser, the offline
  command-rescue classifier across every command family (media, volume, lock,
  screenshot, translate, apps, Google), the natural-language Google layer with
  mocked APIs, and sandbox audio-verb dispatch.
- **`tests/test_voice_toggle.py`** — the continuous voice session (toggle
  on/off, phrase dispatch, error recovery, TTS self-echo guard) and the
  dashboard voice endpoints with the microphone mocked.

Run them locally:

```bash
pip install pytest pytest-cov python-dotenv
pytest
```

CI runs the suite on Linux and Windows, plus a job that compiles every Python
file in the tree. The Windows-specific modules cannot be imported on Linux,
which is why the compile check exists rather than a full import test.

Two bugs were found and fixed while writing these tests:

- `EventBus.unsubscribe` compared callbacks by identity. A bound method such
  as `handler.on_event` is a fresh object on every attribute access, so the
  comparison never matched and subscribers could not be removed.
- The browser URL validator treated `&` as a shell metacharacter, which
  rejected every URL with more than one query parameter — including ordinary
  Google search and YouTube watch links. The URL is passed to `subprocess` as
  a list argument and never reaches a shell, so the check was both wrong and
  unnecessary.

---

## Privacy

J.A.R.V.I.S. is designed to keep telemetry on the machine.

| Data type | Stored in | Sent to external APIs? |
|-----------|-----------|------------------------|
| **Window/desktop context** | Ephemeral memory | No |
| **Mobile notifications** | RAM (`notification_store`) | No |
| **Routine patterns** | `Logs/operational_memory.db` | No |
| **General CLI queries** | `Logs/logs.json` | **Yes** — to Groq/xAI for LLM evaluation |
| **Screen OCR text** | Volatile RAM | **Yes** — if a visual query is invoked |
| **API keys** | `.env` | No |

The *execution* of a command happens locally, but the *meaning* of an
open-ended text query is evaluated remotely. Anything you would not want sent
to a third party should not be typed into a request that needs understanding.

---

## Status and limitations

This is an ambitious solo project that is still under active development.
Being specific about the gaps:

- **Windows-only.** Linux and macOS are not supported, and the test suite
  covers only the platform-independent modules.
- **The test suite is partial.** 371 tests cover the event bus, topic
  vocabulary, URL validation, sandbox routing and refusal, dialogue state,
  the prompt registry, Google integrations, WhatsApp routing, confirmation
  phrases, the conversation bus, anticipation, automation confirmation,
  natural-language command routing, and the voice toggle. The perception,
  automation-executor, and FRIDAY subsystems are still not covered.
- **The legacy codebase is large and uneven.** Around 220 Python files span
  many subsystems, and the lint job deliberately covers only the modules that
  carry tests. Bringing the rest up to standard is real work that has not
  been done.
- **It is not hardened for unattended use.** The security model documents that
  J.A.R.V.I.S. does not provide a secure sandbox and is intended for trusted
  local repositories and trusted networks.
- **FRIDAY requires a shared secret over LAN.** The bridge is not designed
  for exposure beyond a trusted local network.

### Fixed since the last revision

- **Commands survive a bad AI classification.** When the AI router returns
  chat/fallback for a command-shaped request, an offline classifier
  reclassifies and executes it. The sandbox now also dispatches the audio
  verbs (`mute`, `unmute`, `volume_up`, `volume_down`, `set_volume`) it
  previously only validated.
- **Natural-language Google actions.** Reading mail, drafting/sending with a
  confirmation, scheduling meetings with natural times, and adding tasks no
  longer need fixed prefixes.
- **Voice is a toggle in both UIs.** The HUD mic button and the dashboard
  VOICE button drive one continuous listening session.
- **`play_song` now honours its `platform` parameter.** The secure-sandbox
  handler previously resolved every request against YouTube; it now routes
  Spotify requests to Spotify and everything else to YouTube, delegating to the
  same media routine as the deterministic `play ...` command path. Covered by
  `tests/test_sandbox_play_song.py`.
- **The sandbox no longer executes a rejected action.** An invalid
  `system_action` verb used to be logged as rejected but still stored as
  `none` and passed to a privileged approval prompt. It is now refused at both
  compile and validation time.
- **`play X` is deterministic.** It no longer depends on the AI returning the
  right intent (which, when the model was degraded, produced a sandbox
  rejection instead of playback).
- **Degraded AI providers cool down.** A `400` whose body reports a degraded or
  unavailable function now triggers failover and a cooldown, instead of being
  retried on every command.
- **One launcher.** `start_jarvis.bat` replaces `run_jarvis.bat` and
  `run_terminal_dashboard.bat`; the redundant `web_bridge.py` console was
  removed in favour of the in-process dashboard.

---

## Documentation

Engineering blueprints and operational guides live in the `docs/` directory:

- [Architecture & Topology](docs/ARCHITECTURE.md)
- [J.A.R.V.I.S. Core Orchestrator](docs/Jarvis.md)
- [Cognitive Systems](docs/CognitiveSystems.md) — presence, memory, automation
- [The Universal Event Bus](docs/EventBus.md)
- [FRIDAY Mobile Subsystem](docs/FRIDAY.md)
- [VISION Perception Subsystem](docs/Vision.md)
- [Execution Examples](docs/EXAMPLES.md)

---

## License

MIT — see [LICENSE](LICENSE).

**Contact:** [gandhivansh479@gmail.com](mailto:gandhivansh479@gmail.com)
