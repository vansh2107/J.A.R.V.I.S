## 🚀 Startup Orchestration Implementation

### core/startup_orchestrator.py
Manages the 13-phase sequential boot sequence. Each phase must complete before the next begins, eliminating race conditions between agents and background services.

```python
class StartupOrchestrator:
    def run(self, jarvis_engine):
        bus.publish("SystemBootStarted")
        phases = [
            (StartupPhase.CORE_INIT,               self._phase_core_init),
            (StartupPhase.VOICE_READY,             self._phase_voice_ready),
            (StartupPhase.CONTEXT_INIT,            self._phase_context_init),
            (StartupPhase.MEMORY_RESTORE,          self._phase_memory_restore),
            (StartupPhase.BOOT_GREETING,           self._phase_boot_greeting),
            (StartupPhase.STARTUP_ANIMATION,       self._phase_startup_animation),
            (StartupPhase.DAILY_BRIEFING,          self._phase_daily_briefing),
            (StartupPhase.PENDING_TASKS,           self._phase_pending_tasks),
            (StartupPhase.PROACTIVE_SUGGESTIONS,   self._phase_proactive_suggestions),
            (StartupPhase.BACKGROUND_ACTIVATION,   self._phase_background_activation),
            (StartupPhase.NOTIFICATION_ACTIVATION, self._phase_notification_activation),
            (StartupPhase.AMBIENT_ACTIVATION,      self._phase_ambient_activation),
            (StartupPhase.IDLE_LISTENING,          self._phase_idle_listening),
        ]
        for phase, fn in phases:
            self._enter_phase(phase)
            fn()
            self._exit_phase(phase)
        bus.publish("StartupSequenceCompleted")
```

Events published: `SystemBootStarted`, `GreetingCompleted`, `BriefingCompleted`, `StartupSequenceCompleted`.

### core/startup_guard.py
Patches `jarvis_say()` during boot to queue non-critical output and flush it only after the system is fully ready. Critical messages (battery alerts) still fire immediately.

```python
def install_guard():
    """Call at the very top of JarvisEngine.__init__()."""
    import jarvis as _j
    _original = _j.jarvis_say
    _j.jarvis_say = _guarded_jarvis_say   # defers to startup_orchestrator queue

def remove_guard():
    """Called after startup_orchestrator.run() completes."""
    import jarvis as _j
    _j.jarvis_say = _original             # zero overhead from here on
```

---

## 🤖 Multi-Agent Implementation

### core/orchestrator.py
Coordinates 11 specialized agents via an asynchronous Event Bus.

```python
class Orchestrator:
    def _register_default_agents(self):
        from agents.voice_agent        import voice_agent
        from agents.vision_agent       import vision_agent
        from agents.context_agent      import context_agent
        from agents.memory_agent       import memory_agent
        from agents.action_agent       import action_agent
        from agents.workflow_agent     import workflow_agent
        from agents.notification_agent import notification_agent
        from agents.proactive_agent    import proactive_agent
        from agents.reasoning_agent    import reasoning_agent
        from agents.security_agent     import security_agent
        from agents.search_agent       import search_agent
        # testing_agent registered separately when needed
```

---

## 🧪 Testing Agent

`agents/testing_agent.py` is the central testing infrastructure agent. It is currently a stub — the sub-engines (scenario runner, stress tester, regression suite, performance profiler) are not yet implemented. The `testing/` directory (`testing/__init__.py`) provides the package scaffold for future test modules.

---

## 👁️ Vision System Implementation

The Vision system is split into specialized modules for efficiency and precision.

### vision/monitor.py (ScreenMonitor)
Threaded background service that captures the screen and cursor state.
- **Interval**: 1.0s default (configurable via `MONITOR_INTERVAL` in `.env`).
- **DPI Aware**: Automatically handles Windows scaling factors.
- **Grid Overlay**: Injects a 50px/200px coordinate grid for AI grounding.

### vision/accessibility.py (AccessibilityScanner)
Leverages `uiautomation` to extract structural UI data.
- **Window Scoping**: Automatically focuses on the foreground application.
- **Element Mapping**: Converts UI tree nodes into AI-readable descriptions with bounding boxes.

### vision/ocr.py (OCREngine)
Provides text extraction via Tesseract-OCR.
- **Preprocessing**: Grayscale and thresholding via Pillow.
- **Fallback**: AI-based OCR for complex layouts.

### vision/context.py (VisualContextAnalyzer)
Infers user workflow by correlating window titles, active elements, and OCR text.

---

## 🤖 VisionAgent Logic (`agents/vision_agent.py`)

The `VisionAgent` acts as the coordinator for all visual tasks.

```python
class VisionAgent(Agent):
    def handle_task(self, task):
        # 1. Capture snapshot via ScreenMonitor
        # 2. Extract UI Tree via AccessibilityScanner
        # 3. Perform OCR if needed via OCREngine
        # 4. Reason via AIBrain (Groq Vision)
        # 5. Execute DPI-aware grounding actions
```

---

## 🧠 Reasoning & Planning (`agents/reasoning_agent.py`)

The `ReasoningAgent` uses a high-capacity LLM to decompose user intent into executable steps.
- **Intent Detection**: Classified into 40+ intent categories.
- **Visual Grounding**: If intent is vision-dependent (e.g., "click that button"), it requests coordinates from the `VisionAgent`.

---

## 📦 Module Paths

All utility logic lives in `modules/`. Key paths:

| Module | Path |
|--------|------|
| Intent routing & chat | `modules/ai.py` |
| Command execution | `modules/executor.py` |
| World model & workflow inference | `modules/context_engine.py` |
| Long-term memory persistence | `modules/persistent_memory.py` |
| Proactive alert logic | `modules/proactive_intelligence.py` |
| Habit tracking | `modules/behavior.py` |
| Routine sequences | `modules/routine.py` |
| Command parsing | `modules/parser.py` |
| Search wrappers | `modules/search.py` |
| Media controls | `modules/media.py` |
| OS operations | `modules/system.py` |
| WhatsApp messaging | `modules/whatsapp.py` |
| WhatsApp notification listener | `modules/whatsapp_listener.py` |
| YouTube RSS channel ID tool | `modules/RSSextractor.py` |
| Terminal color constants | `modules/colors.py` |
| Multi-agent entry point | `modules/main.py` |

---

## 💾 Multi-Tier Memory

1. **Context (L1)**: Short-term rolling buffer in `ContextAgent` (`modules/context_engine.py`).
2. **Session (L2)**: Persistent snapshots in `logs/sessions.json` managed by `MemoryAgent`.
3. **Habit (L3)**: Pattern mining from `logs/logs.json` managed by `MemoryAgent`.

All persistent data files live under `logs/`:

| File | Contents |
|------|----------|
| `logs/memory.json` | Preferences, baselines, tasks, usage counters |
| `logs/logs.json` | Command & action history |
| `logs/sessions.json` | Session snapshots for restore |
| `logs/routines.json` | Saved named routines |
| `logs/hud_position.json` | HUD window position |
| `logs/event_history.jsonl` | Event bus history |

---

**Last updated:** 2026-05-10
