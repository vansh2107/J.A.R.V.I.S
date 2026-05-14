# J.A.R.V.I.S. Cognitive Ecosystem

> **J**ust **A** **R**ather **V**ersatile **I**nterface **S**ystem

## Introduction

J.A.R.V.I.S. is a production-grade, distributed AI cognitive architecture. Far beyond a simple conversational chatbot, it is an asynchronous, multi-agent ecosystem designed to observe, learn, and orchestrate across both desktop and mobile environments. 

Rather than relying entirely on slow, expensive LLM inferences, J.A.R.V.I.S. utilizes a hybrid execution pipeline. It leverages localized deterministic heuristics for rapid system control, while utilizing advanced AI models (Groq, xAI) for contextual extraction, visual perception, and dynamic response generation. 

Through its universal `EventBus`, isolated subsystems—such as **VISION** (Desktop Perception), **FRIDAY** (Mobile Companion), and the **Operational Memory Engine**—communicate asynchronously. This allows J.A.R.V.I.S. to silently map your habits, infer your presence, self-heal during network failures, and proactively execute automation workflows without requiring manual invocation.

---

## Features

- **Ambient Intelligence & Presence:** Distills raw desktop telemetry and mobile Wi-Fi/Battery heartbeats into stable, semantic user states (e.g., `CODING`, `MEETING`, `AWAY`).
- **Operational Habit Tracking:** An isolated memory engine tracks sequential application usage and context state over time, automatically identifying and surfacing behavioral habits via statistical modeling.
- **Proactive Automation:** Triggers multi-step execution plans autonomously based on temporal contexts or habit recognition (e.g., automatically silencing the Android device and launching Spotify when a coding session is detected).
- **FRIDAY Mobile Bridge:** A bidirectional LAN-based WebSocket integration with an Android Flutter app. It mirrors mobile notifications, executes phone commands, and enables J.A.R.V.I.S. to read your WhatsApp messages aloud.
- **VISION Perception Subsystem:** A daemonized screen-monitoring engine equipped with OCR capabilities and an AI-bridge to semantically understand your active desktop environment.
- **Self-Healing Architecture:** Integrated background `HealthManager` utilizing Circuit Breakers and Exponential Backoff to autonomously recover failing websocket connections or crashed modules.
- **Unified Operational HUD:** A native, zero-dependency FastAPI-driven dashboard offering real-time observability of event streams, health badges, automation traces, and presence states.
- **Contextual Dialogue Stack:** Maintains short-term conversational context, allowing rapid multi-turn execution (e.g., "What's the weather in Tokyo?" -> "What time is it there?").

---

## Installation Guide

J.A.R.V.I.S. operates strictly on Windows (10/11) due to deep native OS and COM integrations. Python 3.10+ is required.

```bash
# 1. Clone the repository
git clone https://github.com/your-username/J.A.R.V.I.S.git
cd J.A.R.V.I.S

# 2. Initialize a Python Virtual Environment
python -m venv .venv
.venv\Scripts\activate

# 3. Install required dependencies
pip install -r requirements.txt

# 4. Configure Environment Variables
cp .env.example .env
# Open .env and add your required Groq or xAI API keys, as well as the FRIDAY PSK Token.

# 5. Launch the Ecosystem
run_jarvis.bat
```

---

## Phone Integration (FRIDAY)

FRIDAY allows J.A.R.V.I.S. to cross the desktop boundary into your Android mobile device.

1. **Enable Developer Mode & Wireless Debugging:**
   On your Android device, unlock Developer Options and enable "Wireless Debugging" and "USB Debugging".
2. **Compile the Flutter App:**
   ```bash
   cd FRIDAY/jarvis_mobile
   flutter pub get
   flutter build apk
   flutter install
   ```
3. **Bridge Configuration:**
   - Launch J.A.R.V.I.S. on your desktop. The boot orchestrator will start the `FridayServer` on `0.0.0.0:PORT`.
   - Open the FRIDAY app on your phone.
   - Enter your desktop's LAN IP Address and the `SECRET_TOKEN` specified in your `.env`.
4. **Verification:**
   Upon a successful `HELLO` handshake, the desktop CLI will log `PHONE CONNECTED` and begin ingesting battery telemetry and notifications.

---

## Configuration

J.A.R.V.I.S. utilizes local JSON files to map non-volatile preferences without database overhead.

### Behavior Baselines (`Logs/memory.json`)
```json
{
  "base_start_time": "09:00",
  "base_sleep_time": "23:00"
}
```
These values ground the Context Engine, allowing it to determine if you are working "late" or waking "early", dynamically adjusting J.A.R.V.I.S.'s conversational tone and automation triggers.

### YouTube Subscriptions
J.A.R.V.I.S. monitors YouTube channels using RSS feeds, avoiding quota-heavy API keys. You can extract a Channel ID using the built-in module:
```bash
python Modules/RSSextractor.py
```
Paste a standard YouTube URL, and the tool will resolve the internal XML channel ID, which can then be added to the memory manifest.

---

## Project Architecture

J.A.R.V.I.S. strictly enforces decoupling. Modules do not import each other directly; they communicate via a centralized `EventBus` using priority-tiered asynchronous queues.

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

### Runtime Lifecycle
1. **Boot Orchestration:** `startup_orchestrator.py` sequentially loads the system in 13 distinct stages, ensuring the Event Bus, databases, and background WebSockets are bound before user input is accepted.
2. **Telemetry Ingestion:** `VISION` hooks Windows UI trees; `FRIDAY` streams mobile notifications. Both flood the `EventBus`.
3. **Cognitive Distillation:** The `PresenceEngine` filters noise into stable states. `OperationalMemory` records these states into SQLite to build associative habit matrices.
4. **Action Routing:** The `IntentRouter` intercepts CLI/Voice input. If an action is deterministic (e.g., "Mute volume"), it executes natively via the OS. If it is complex, it is routed to an LLM.

---

## Privacy

J.A.R.V.I.S. is designed to be highly localized. It does not send your personal telemetry to the cloud.

| Data Type | Stored In | Sent to External APIs? |
|-----------|-----------|------------------------|
| **Window/Desktop Context** | Ephemeral Memory | No |
| **Mobile Notifications** | RAM (`notification_store`) | No |
| **Routine Patterns** | `Logs/operational_memory.db` | No |
| **General CLI Queries** | `Logs/logs.json` | **Yes** (to Groq/xAI for LLM evaluation) |
| **Screen OCR Text** | Volatile RAM | **Yes** (if a visual query is invoked) |
| **API Keys** | `.env` | No |

*Note: J.A.R.V.I.S. relies on Groq and xAI for intent parsing and conversational response generation. While the underlying execution happens locally, the semantic meaning of your explicit text queries is evaluated remotely.*

---

## Documentation Links

For comprehensive engineering blueprints and operational guides, reference the `/Docs` directory:

- [Architecture & Topology](Docs/Architecture.md)
- [J.A.R.V.I.S. Core Orchestrator](Docs/Jarvis.md)
- [Cognitive Systems (Presence, Memory, Automation)](Docs/CognitiveSystems.md)
- [The Universal Event Bus](Docs/EventBus.md)
- [FRIDAY Mobile Subsystem](Docs/Friday.md)
- [VISION Perception Subsystem](Docs/Vision.md)
- [Execution Examples](Docs/Examples.md)

---

**Made with ❤️ for productivity and cognitive automation.**  
📬 **Contact:** [techcoddy@gmail.com](mailto:techcoddy@gmail.com)
