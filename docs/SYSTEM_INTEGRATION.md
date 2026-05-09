# System Integration Architecture

J.A.R.V.I.S. now features a deep System Integration Layer that provides the assistant with operational control over the operating system, applications, processes, and development environments.

---

## 🏗️ Architecture

The **SystemIntegration** module (`core/system_integration.py`) acts as the central intelligence layer for all OS-level operations.

### 1. Window & Application Control
J.A.R.V.I.S. no longer blindly launches applications; it understands their current state:
- **Smart Launching**: Before opening an app, J.A.R.V.I.S. checks if it is already running. If found, it restores and focuses the existing window instead of launching a duplicate instance.
- **Window Management**: Capable of focusing, minimizing, and restoring windows by title or application name.
- **Process Management**: Can list all active user processes and force-terminate unresponsive or "distracting" applications.

### 2. IDE & Development Integration
Specifically optimized for developers:
- **VS Code Integration**: Deep support for opening files, folders, and entire projects via the `code` CLI.
- **Workflow Restoration**: Automatically detect and restore your coding environment (VS Code + Terminal + Browser research tabs).

### 3. Hardware & Settings Control
- **Volume Management**: Precise control over system audio levels.
- **Display & Power**: Placeholder logic for brightness and power state management (future extensibility).

---

## 🗣️ Supported Commands

### Application Management
- **"Open VS Code"**: Launches Code or focuses it if already open.
- **"Focus Chrome"**: Brings the Chrome browser to the foreground.
- **"Kill Spotify"**: Force-closes the Spotify process.
- **"Minimize everything"**: Clears the desktop by minimizing all windows.

### Development Workflows
- **"Open my project at C:\path\to\repo"**: Opens the specified path in VS Code.
- **"Continue coding"**: Restores the last active IDE session and related resources.

### System Settings
- **"Set volume to 50"**: Adjusts system audio level.
- **"Mute system"**: Silences all audio output.

---

## 📡 Event-Driven Integration

The System Layer publishes telemetry to the **Event Bus**:
- `AppChanged`: Published when a new foreground window is detected.
- `ProcessTerminated`: Published after a successful `kill` operation.
- `SystemStateChanged`: Background events for hardware or session transitions.

---

## 🛡️ Safety & Reliability

- **Process Filtering**: Critical system processes (like `svchost.exe` or `lsass.exe`) are protected from termination.
- **Graceful Degradation**: If a specific OS API or external tool (like `nircmd`) is missing, the system falls back to standard shell commands or ignores the request safely.
- **User Confirmation**: Irreversible actions like `kill` or large file operations trigger a verbal confirmation in high-personality modes.

---

**See Also:**
- [Context Engine](CONTEXT_ENGINE.md) — Real-time window and media monitoring
- [Vision System](VISION_SYSTEM.md) — Visual desktop awareness
- [Action Executor](../modules/executor.py) — Core command mapping
