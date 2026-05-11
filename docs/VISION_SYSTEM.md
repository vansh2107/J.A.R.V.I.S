# Vision System Documentation

The J.A.R.V.I.S Vision System provides real-time visual awareness, UI understanding, and desktop interaction capabilities. Activate it by prefixing any command with **"vision"**.

## Wake Word

| Prefix | Routes to |
|--------|-----------|
| `vision <task>` | Vision agent — screen OCR, clicking, task automation |
| `vision` (alone) | "Vision system online. What should I do, Boss?" |

**Examples:**
```
vision what's on screen
vision click the submit button
vision open word and type hello world
vision read this error
vision summarize this page
```

---

## 🏗️ Architecture

The system is modular, consisting of several specialized services integrated into the `VisionAgent`.

### 1. Vision Agent (`vision/agent.py`)
The primary orchestrator. Routes commands to `analyze_screen()` or `run_task()` based on keywords. Lazy-initialised on first `vision ...` command — no startup cost if unused.

### 2. Screen Capture Service (`vision/screen.py`, `vision/monitor.py`)
- **Background Monitoring**: Continuous 1s capture in a dedicated thread.
- **Efficient Capture**: Uses `mss` for high-performance, low-latency screenshots.
- **Multi-Monitor**: Supports selecting specific monitors or the entire virtual desktop.
- **Visual Overlays**: Automatically draws cursor crosshairs and coordinate grids for AI reasoning.

### 3. Accessibility Tree Integration (`vision/accessibility.py`)
- **UI Automation (UIA)**: Uses Windows native accessibility APIs to fetch structural UI metadata.
- **Deterministic Targeting**: Precisely identifies buttons, fields, and tabs without relying solely on computer vision.

### 4. OCR Engine (`vision/ocr.py`)
- **Text Extraction**: Extracts text from the whole screen or specific regions.
- **Local Fallback**: Uses `pytesseract` for fast local extraction.

### 5. Visual Context Analyzer (`vision/context.py`)
- **Workflow Inference**: Infers if the user is coding, debugging, browsing, or communicating.
- **Focus Tracking**: Monitors the active window and interactive elements.

### 6. Screenshot Memory System (`vision/memory.py`)
- **Snapshots**: Stores lightweight JPEG snapshots for workflow recall.
- **Cleanup Policy**: Automatically manages storage based on file count and age.

---

## 🤖 Integrated Agents

- **Vision Agent**: Understands the screen and finds elements.
- **Reasoning Agent**: Plans tasks using visual context (e.g., "Click the blue button").
- **Action Agent**: Executes clicks and keystrokes at coordinates provided by Vision.
- **Context Agent**: Integrates visual workflow data into the global world model.

---

## 📋 Example Commands

```
vision what's on my screen
vision read this error
vision click the [Element Name]
vision summarize this page
vision open word and type hello world
vision close that popup
vision translate the screen
```

---

## ⚙️ Configuration (`.env`)

| Variable | Default | Description |
|----------|---------|-------------|
| `GROQ_API_KEY` | — | Required. Groq API key for vision + brain models |
| `GROQ_VISION_MODEL` | `meta-llama/llama-4-scout-17b-16e-instruct` | Model for screen analysis |
| `GROQ_BRAIN_MODEL` | `llama-3.3-70b-versatile` | Model for task planning |
| `SCREEN_CAPTURE_INTERVAL` | `0.8` | Seconds between screen captures |
| `MONITOR_INTERVAL` | `1.0` | Background monitor poll interval |
| `MAX_TASK_STEPS` | `20` | Max steps before giving up on a task |
| `WAKE_WORD` | `vision` | Prefix that routes to the Vision agent |

---

## 🛡️ Privacy & Performance

- **Local Processing**: OCR and UI tree scanning are performed locally.
- **Efficient Caching**: The background monitor ensures the latest frame is always available without redundant captures.
- **Lazy Init**: The Vision agent and screen monitor only start on the first `vision ...` command.
- **Cleanup**: Screenshot memory is transient and automatically purged.

---

**See Also:**
- [Voice + Vision Integration](VOICE_VISION_INTEGRATION.md)
- [Architecture](ARCHITECTURE.md)
