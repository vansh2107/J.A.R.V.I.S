# Vision System Documentation

The J.A.R.V.I.S Vision System provides real-time visual awareness, UI understanding, and desktop interaction capabilities.

## 🏗️ Architecture

The system is modular, consisting of several specialized services integrated into the `VisionAgent`.

### 1. Vision Agent (`agents/vision_agent.py`)
The primary interface for the Multi-Agent Architecture. It orchestrates analysis tasks and manages the vision lifecycle.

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

- **"What's on my screen?"**: AI-powered visual description.
- **"Read this error"**: Extracts and interprets on-screen text/popups.
- **"Click the [Element Name]"**: Uses UI Automation or Visual Grounding to target elements.
- **"Summarize this page"**: Combines OCR and AI to explain the active view.

---

## 🛡️ Privacy & Performance

- **Local Processing**: OCR and UI tree scanning are performed locally.
- **Efficient Caching**: The background monitor ensures the latest frame is always available without redundant captures.
- **Cleanup**: Screenshot memory is transient and automatically purged.
