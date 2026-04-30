# J.A.R.V.I.S. Hybrid AI Engine

## 🌟 Introduction

J.A.R.V.I.S. (Just A Rather Versatile Interface System) is a high-performance, hybrid AI assistant for Windows.

It combines:

* ⚡ **Instant command execution (no AI delay)**
* 🧠 **Cloud intelligence (Grok/Groq)**
* 🛡️ **Local fallback (Ollama TinyLlama)**

The result:

> A fast, reliable assistant that works **online, offline, and under rate limits**.

---

## ⚡ Quick Demo

```
play faded on brave
→ Plays instantly (no clicks)

go to vscode
→ Switches window instantly

pause
→ Pauses playback

what’s the weather in Ahmedabad
→ Returns live weather
```

---

## 🧠 Core Architecture (Hybrid AI)

JARVIS uses a **dual-brain system**:

* **Primary (Cloud AI)**
  Grok / Groq (Llama-3.3-70B) for fast, high-quality responses

* **Fallback (Local AI)**
  TinyLlama via Ollama when:

  * Rate limits hit
  * No internet
  * API fails

👉 Ensures **zero downtime**

---

## ⚡ Instant Command Engine (Key Feature)

Most actions DO NOT use AI.

Commands like:

* `play`
* `open`
* `go to`
* `pause`, `resume`, `next`

→ execute **instantly**

Benefits:

* No latency
* No API usage
* Works offline
* Fully deterministic

---

## ⚡ Smart Tab Management (No Browser Clutter)

* Reuses existing YouTube / Spotify sessions
* Uses **address bar overwrite (Ctrl + L)** instead of opening new tabs
* Detects Spotify desktop app and uses native `spotify:` protocol

👉 Result:

> Clean, controlled media experience without tab spam

---

## 📊 Rate-Limit Safe System

Designed for free-tier APIs:

* Tracks:

  * Requests per minute/day
  * Token usage
* Stores usage in `memory.json`
* Switches to local AI BEFORE hitting limits

👉 No sudden failures

---

## 🧠 Memory + Learning

* Remembers:

  * Last app
  * Last song
  * Preferred browser/platform
* Learns from usage patterns:

  * Auto-adjusts preferences
* Persistent across sessions

---

## 🎤 Voice Input (Controlled)

* Press `Ctrl + L` or type `voice`
* Converts speech → text
* **User confirms before execution**

👉 Prevents misfires

---

## 🌤️ System Intelligence

* ⏱️ Time & Date (IST aware)
* 🌦️ Weather via `wttr.in`
* 🎵 Real playback state detection (no desync)

---

## 🎨 Terminal UI

* Live syntax highlighting:

  * Blue → Commands
  * Magenta → Chat
  * Orange → Exit
* Thinking animation
* Clean, human-like responses

---

## 🏗️ Architecture Overview

```mermaid
flowchart TD
    A[User Input] --> B{Command?}
    B -- Yes --> C[Instant Execution]
    B -- No --> D[AI Router]
    D --> E[Cloud AI]
    E -->|Fail| F[Local AI]
    C --> G[System Actions]
    F --> G
```

---

## 📦 Installation

### 1. Install dependencies

```bash
pip install pywin32 psutil pyautogui requests SpeechRecognition PyAudio youtube-search-python python-dotenv
```

### 2. Setup API key

Create `.env` file:

```env
XAI_API_KEY=your_api_key_here
```

Supports:

* Groq (`gsk_`)
* Grok (`xai-`)

---

### 3. Optional (Local fallback)

Install Ollama:
https://ollama.com

Run:

```bash
ollama run tinyllama
```

---

### 4. Run

```bash
python jarvis.py
```

---

## ▶️ Usage

### Commands

| Command                 | Action          |
| ----------------------- | --------------- |
| `play <song>`           | Plays media     |
| `open <app>`            | Opens app       |
| `go to <app>`           | Switches window |
| `pause / resume / next` | Media control   |
| `voice`                 | Voice input     |
| `exit`                  | Quit            |

---

### AI Queries

* “What is a black hole?”
* “Weather in Ahmedabad”
* “What time is it?”

---

## 🔒 Privacy & Reliability

* Commands processed locally
* AI only used when required
* HTTPS for cloud calls
* Local fallback ensures uptime

---

## 🚀 Extending JARVIS

Add new features by:

1. Extending `IntentRouter`
2. Adding handler in `ActionExecutor`
3. Creating function in `SystemActions`

---

## 🧠 What Makes This Different

Most assistants:

* Depend fully on AI
* Break on rate limits
* Have latency

JARVIS:

* Uses AI only when needed
* Works offline
* Executes instantly

---

## 📜 License

Open-source and free to use. Modify, extend, and build on top of it.

---

## ⚡ Final Note

This is not just a chatbot.

> It’s a **hybrid command + AI execution system**

Designed for speed, reliability, and real-world usage.
