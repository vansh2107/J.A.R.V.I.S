"""
core/startup_orchestrator.py - J.A.R.V.I.S Centralized Boot Orchestrator

ARCHITECTURE:
  - Single global speech lock: only ONE module speaks at a time
  - Every stage BLOCKS until speech + print fully complete before next starts
  - No background printing during active speech
  - No module may self-execute — all output goes through this orchestrator
  - Fully deterministic state machine with strict stage transitions

BOOT ORDER (10 stages):
  STAGE 1  → BOOTING       Core initialization (silent)
  STAGE 2  → GREETING      "Good afternoon, Boss. Welcome back."
  STAGE 3  → BRIEFING      "Here's your daily briefing." + trends + news + weather
  STAGE 4  → TASKS         Pending / overdue tasks
  STAGE 5  → CONTEXT       Resume context ("You were coding a few minutes ago.")
  STAGE 6  → STATS         Personal stats (sleep, app usage, songs, productivity)
  STAGE 7  → CONTENT       YouTube new videos
  STAGE 8  → READY         "Ready when you are, Boss."  ← ONLY ONCE, ABSOLUTE END
  STAGE 9  → BACKGROUND    Background monitors activate (silent)
  STAGE 10 → IDLE          Main input loop

RULES:
  - "Ready, Boss." / "Ready when you are, Boss." appears EXACTLY ONCE at STAGE 8
  - daily_briefing() must NOT print its own ready line
  - whatsapp_listener banner suppressed during boot
  - All TTS is synchronous — next stage waits for speech to finish
"""

from __future__ import annotations

import logging
import queue
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional

from event_bus import bus, EventPriority


# ---------------------------------------------------------------------------
# BOOT STAGES
# ---------------------------------------------------------------------------

class BootStage(Enum):
    """Strict sequential boot stages. Transitions are one-way only."""
    BOOTING    = auto()   # 1. silent core init
    GREETING   = auto()   # 2. cinematic greeting banner + TTS
    BRIEFING   = auto()   # 3. daily briefing (trends → news → weather)
    TASKS      = auto()   # 4. pending / overdue tasks
    CONTEXT    = auto()   # 5. resume context ("You were coding...")
    STATS      = auto()   # 6. personal stats (sleep, apps, songs)
    CONTENT    = auto()   # 7. YouTube new videos
    READY      = auto()   # 8. "Ready when you are, Boss." — ONCE, FINAL
    BACKGROUND = auto()   # 9. background monitors activate (silent)
    IDLE       = auto()   # 10. main input loop


STAGE_LABELS: Dict[BootStage, str] = {
    BootStage.BOOTING:    "Core Initialization",
    BootStage.GREETING:   "Greeting",
    BootStage.BRIEFING:   "Daily Briefing",
    BootStage.TASKS:      "Pending Tasks",
    BootStage.CONTEXT:    "Resume Context",
    BootStage.STATS:      "Personal Stats",
    BootStage.CONTENT:    "Content Updates",
    BootStage.READY:      "Ready",
    BootStage.BACKGROUND: "Background Activation",
    BootStage.IDLE:       "Idle Listening",
}

# Timeout per stage in seconds — prevents deadlocks
STAGE_TIMEOUTS: Dict[BootStage, float] = {
    BootStage.BOOTING:    12.0,
    BootStage.GREETING:   30.0,   # includes synchronous TTS
    BootStage.BRIEFING:   120.0,  # network calls (trends + news + weather)
    BootStage.TASKS:      15.0,
    BootStage.CONTEXT:    15.0,
    BootStage.STATS:      10.0,
    BootStage.CONTENT:    30.0,   # YouTube RSS fetch
    BootStage.READY:      10.0,
    BootStage.BACKGROUND: 10.0,
    BootStage.IDLE:       2.0,
}


# ---------------------------------------------------------------------------
# GLOBAL SPEECH LOCK
# ---------------------------------------------------------------------------

class _SpeechLock:
    """
    Global mutex that ensures only ONE module speaks at a time.

    During boot: all jarvis_say() calls block until the lock is free.
    After boot: deactivated — zero overhead on normal operation.
    """

    def __init__(self):
        self._lock       = threading.Lock()
        self._active     = True
        self._owner      = ""
        self._lock_meta  = threading.Lock()

    def acquire(self, owner: str = "", timeout: float = 60.0) -> bool:
        if not self._active:
            return True
        acquired = self._lock.acquire(timeout=timeout)
        if acquired:
            with self._lock_meta:
                self._owner = owner
        return acquired

    def release(self) -> None:
        if not self._active:
            return
        with self._lock_meta:
            self._owner = ""
        try:
            self._lock.release()
        except RuntimeError:
            pass

    def deactivate(self) -> None:
        """Call after boot completes — lock becomes a no-op."""
        self._active = False
        try:
            self._lock.release()
        except RuntimeError:
            pass

    def is_active(self) -> bool:
        return self._active

    def current_owner(self) -> str:
        with self._lock_meta:
            return self._owner

    class _Ctx:
        def __init__(self, lock: "_SpeechLock", owner: str, timeout: float):
            self._lock    = lock
            self._owner   = owner
            self._timeout = timeout
            self._ok      = False

        def __enter__(self):
            self._ok = self._lock.acquire(self._owner, self._timeout)
            return self

        def __exit__(self, *_):
            if self._ok:
                self._lock.release()

    def held_by(self, owner: str, timeout: float = 60.0) -> "_Ctx":
        return self._Ctx(self, owner, timeout)


# Global singleton — imported by startup_guard.py
speech_lock = _SpeechLock()


# ---------------------------------------------------------------------------
# DEFERRED MESSAGE (for messages generated before boot completes)
# ---------------------------------------------------------------------------

@dataclass(order=True)
class _Deferred:
    priority:  int
    timestamp: float = field(compare=False)
    source:    str   = field(compare=False)
    text:      str   = field(compare=False)
    color:     str   = field(compare=False, default="")


# ---------------------------------------------------------------------------
# BOOT STATE
# ---------------------------------------------------------------------------

@dataclass
class BootState:
    stage:          BootStage = BootStage.BOOTING
    boot_completed: bool      = False
    is_speaking:    bool      = False
    active_stage:   str       = "Booting"
    stage_timings:  Dict[str, float] = field(default_factory=dict)
    errors:         List[str]        = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stage":          STAGE_LABELS.get(self.stage, str(self.stage)),
            "boot_completed": self.boot_completed,
            "is_speaking":    self.is_speaking,
            "active_stage":   self.active_stage,
            "stage_timings":  self.stage_timings,
            "errors":         self.errors,
        }


# ---------------------------------------------------------------------------
# BOOT ORCHESTRATOR
# ---------------------------------------------------------------------------

class StartupOrchestrator:
    """
    Centralized Boot Orchestrator for J.A.R.V.I.S.

    Enforces strict sequential execution of all 10 boot stages.
    Every stage must complete — including all TTS — before the next begins.
    No module may speak or print outside of its assigned stage.

    Usage (jarvis.py __main__):
        from core.startup_orchestrator import startup_orchestrator
        startup_orchestrator.run(jarvis_engine)
    """

    def __init__(self):
        self.state         = BootState()
        self._deferred_q:  queue.PriorityQueue = queue.PriorityQueue()
        self._stage_lock   = threading.Lock()
        self._complete_evt = threading.Event()
        self._engine: Any  = None

    # ── Public API ────────────────────────────────────────────────────────

    def run(self, jarvis_engine: Any) -> None:
        """
        Execute all 10 boot stages in strict order.
        Blocks the main thread until boot is complete.
        Called once from jarvis.py __main__.
        """
        self._engine = jarvis_engine
        t0 = time.perf_counter()

        logging.info("BootOrchestrator: Boot sequence initiated.")
        bus.publish("SystemBootStarted", {"timestamp": datetime.now().isoformat()},
                    priority=EventPriority.HIGH, source="boot_orchestrator")

        stages = [
            (BootStage.BOOTING,    self._stage_booting),
            (BootStage.GREETING,   self._stage_greeting),
            (BootStage.BRIEFING,   self._stage_briefing),
            (BootStage.TASKS,      self._stage_tasks),
            (BootStage.CONTEXT,    self._stage_context),
            (BootStage.STATS,      self._stage_stats),
            (BootStage.CONTENT,    self._stage_content),
            (BootStage.READY,      self._stage_ready),
            (BootStage.BACKGROUND, self._stage_background),
            (BootStage.IDLE,       self._stage_idle),
        ]

        for stage, fn in stages:
            self._enter(stage)
            try:
                fn()
            except Exception as exc:
                self.state.errors.append(f"{STAGE_LABELS[stage]}: {exc}")
                logging.error(f"BootOrchestrator: Stage {stage.name} failed: {exc}")
            finally:
                self._exit(stage)

        # Boot complete
        self.state.boot_completed = True
        speech_lock.deactivate()

        total_ms = (time.perf_counter() - t0) * 1000
        logging.info(f"BootOrchestrator: Boot complete in {total_ms:.0f}ms.")

        bus.publish("StartupSequenceCompleted", {
            "duration_ms": total_ms,
            "stages":      self.state.stage_timings,
            "errors":      self.state.errors,
        }, priority=EventPriority.HIGH, source="boot_orchestrator")

        self._complete_evt.set()
        self._drain_deferred()

    def is_boot_complete(self) -> bool:
        return self.state.boot_completed

    def wait_for_boot(self, timeout: float = 120.0) -> bool:
        return self._complete_evt.wait(timeout=timeout)

    def defer_output(self, text: str, color: str = "",
                     source: str = "unknown", priority: int = 5) -> None:
        """Queue a message for delivery after boot completes."""
        self._deferred_q.put(_Deferred(
            priority=priority, timestamp=time.time(),
            source=source, text=text, color=color,
        ))
        logging.debug(f"BootOrchestrator: Deferred [{source}] '{text[:60]}'")

    def get_state(self) -> Dict[str, Any]:
        return self.state.to_dict()

    # ── Stage Lifecycle ───────────────────────────────────────────────────

    def _enter(self, stage: BootStage) -> None:
        with self._stage_lock:
            self.state.stage        = stage
            self.state.active_stage = STAGE_LABELS.get(stage, str(stage))
            self._stage_start       = time.perf_counter()

        bus.publish(f"BootStage_{stage.name}", {
            "stage": stage.name, "label": STAGE_LABELS.get(stage, ""),
        }, priority=EventPriority.LOW, source="boot_orchestrator")

        logging.info(f"BootOrchestrator: ── {STAGE_LABELS[stage]} ──")

    def _exit(self, stage: BootStage) -> None:
        elapsed = (time.perf_counter() - self._stage_start) * 1000
        self.state.stage_timings[stage.name] = round(elapsed, 1)

        bus.publish(f"BootStage_{stage.name}_Done", {
            "stage": stage.name, "duration_ms": elapsed,
        }, priority=EventPriority.LOW, source="boot_orchestrator")

        logging.info(f"BootOrchestrator: ✓ {STAGE_LABELS[stage]} ({elapsed:.0f}ms)")

    # ── Helper: speak synchronously and wait for TTS to finish ───────────

    def _say(self, text: str, color: str = "") -> None:
        """
        Print + speak synchronously. Blocks until TTS completes.
        Uses the global speech lock — no other module can speak concurrently.
        """
        try:
            from jarvis import jarvis_say as _say
            _say(text, color)
            # Wait for the TTS queue to drain before returning
            self._wait_for_tts()
        except Exception as exc:
            logging.debug(f"BootOrchestrator._say failed: {exc}")

    def _wait_for_tts(self, timeout: float = 90.0) -> None:
        """Block until the jarvis.py speech queue is empty and TTS is done."""
        try:
            import jarvis as _j
            _j._wait_for_tts_drain(timeout)
        except Exception:
            time.sleep(0.5)

    # ── STAGE 1: BOOTING ─────────────────────────────────────────────────

    def _stage_booting(self) -> None:
        """
        Silent core initialization.
        Starts the web dashboard first (it must be up before any dialogue),
        then waits for the context engine's first poll and persistent memory.
        No output — all systems initialize silently.
        """
        # The dashboard is availability infrastructure: it opens before the
        # greeting and briefing so the user sees system online, clock and
        # service states while the assistant is still warming up. Everything
        # else (presence, automation, collectors, VERONICA) initializes in
        # the BACKGROUND stage without delaying the UI.
        self._start_dashboard()

        # Wait for context engine first poll (up to 6s)
        deadline = time.time() + 6.0
        while time.time() < deadline:
            try:
                from modules import context_engine
                if context_engine.get_context() is not None:
                    break
            except Exception:
                pass
            time.sleep(0.3)

        # Give persistent memory time to load
        time.sleep(0.4)

        bus.publish("CoreInitialized", {}, priority=EventPriority.MEDIUM,
                    source="boot_orchestrator")

    def _start_dashboard(self) -> None:
        """Bring the web dashboard up as early as possible; never fatal."""
        engine = self._engine
        if engine is None:
            return
        try:
            from dashboard import DashboardManager
            if getattr(engine, "dashboard_manager", None) is None:
                engine.dashboard_manager = DashboardManager(port=8080)
                # Give the dashboard a reference to the engine so the web chat
                # UI can route typed messages into handle_command.
                engine.dashboard_manager._jarvis_engine = engine
                engine.dashboard_manager.start()
                logging.debug("BootOrchestrator: Operational Dashboard UI started on port 8080.")
        except Exception as exc:
            # A dashboard failure must never prevent the assistant from booting.
            logging.debug(f"BootOrchestrator: Could not start Operational Dashboard: {exc}")

    # ── STAGE 2: GREETING ────────────────────────────────────────────────

    def _stage_greeting(self) -> None:
        """
        Cinematic boot greeting — the FIRST and ONLY output during early boot.
        Synchronous TTS blocks until speech finishes before stage exits.
        """
        with speech_lock.held_by("Greeting", STAGE_TIMEOUTS[BootStage.GREETING]):
            self.state.is_speaking = True
            try:
                self._deliver_greeting()
            finally:
                self.state.is_speaking = False

        bus.publish("GreetingCompleted", {}, priority=EventPriority.MEDIUM,
                    source="boot_orchestrator")

    def _deliver_greeting(self) -> None:
        try:
            from jarvis import SystemActions
            greeting = SystemActions.get_startup_greeting()
        except Exception:
            greeting = "Good day, Boss. J.A.R.V.I.S. online."

        try:
            from utilities.colors import Colors
        except Exception:
            class Colors:
                CYAN = '\033[96m'; YELLOW = '\033[93m'
                GREEN = '\033[92m'; BOLD = '\033[1m'; END = '\033[0m'

        # Print banner
        print("\n" + "=" * 52)
        print(f"  {Colors.CYAN}{Colors.BOLD}{greeting}{Colors.END}")
        print(f"  {Colors.YELLOW}{datetime.now().strftime('%A, %B %d  |  %I:%M %p')}{Colors.END}")
        print("=" * 52)
        print(f"  STATUS: {Colors.GREEN}{Colors.BOLD}SYSTEM ONLINE{Colors.END}")
        print("=" * 52 + "\n")

        # Synchronous TTS — blocks until speech finishes
        safe = greeting.replace('"', "'")
        ps = (
            'Add-Type -AssemblyName System.Speech; '
            '$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
            '$s.Rate = 1; '
            f'$s.Speak("{safe}"); '
            'Start-Sleep -Milliseconds 500; '
            '$s.Speak("System Online.");'
        )
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=25,
            )
        except Exception as exc:
            logging.debug(f"BootOrchestrator: greeting TTS failed: {exc}")

        # Cinematic pause before briefing
        time.sleep(0.5)

    # ── STAGE 3: BRIEFING ────────────────────────────────────────────────

    def _stage_briefing(self) -> None:
        """
        Daily briefing: header → trending → news → weather.
        Runs at most once per calendar day.
        Does NOT print a "Ready" line — that belongs to STAGE 8 only.
        """
        with speech_lock.held_by("Briefing", STAGE_TIMEOUTS[BootStage.BRIEFING]):
            self.state.is_speaking = True
            try:
                self._run_briefing()
            finally:
                self.state.is_speaking = False

        bus.publish("BriefingCompleted", {}, priority=EventPriority.MEDIUM,
                    source="boot_orchestrator")

    def _run_briefing(self) -> None:
        try:
            from jarvis import BehaviorTracker, daily_briefing
        except Exception as exc:
            logging.error(f"BootOrchestrator: briefing import failed: {exc}")
            return

        engine = self._engine
        if not engine:
            return
        memory = getattr(engine, "memory", None)
        if not memory:
            return

        today = BehaviorTracker.get_today_date()
        if getattr(memory, "last_briefing_date", "") == today:
            logging.debug("BootOrchestrator: Briefing already delivered today — skipping.")
            return

        # Mark before running so a crash mid-briefing doesn't repeat it
        memory.last_briefing_date = today
        memory.save_memory()

        # daily_briefing() is fully synchronous — each line waits for TTS
        daily_briefing(memory)

    # ── STAGE 4: TASKS ───────────────────────────────────────────────────

    def _stage_tasks(self) -> None:
        """Tasks are now announced inside daily_briefing (STAGE 3). No-op."""
        pass

    def _announce_tasks(self) -> None:
        pass  # kept for compatibility

    # ── STAGE 5: CONTEXT ─────────────────────────────────────────────────

    def _stage_context(self) -> None:
        """Resume context: 'You were coding a few minutes ago, Boss.'"""
        with speech_lock.held_by("Context", STAGE_TIMEOUTS[BootStage.CONTEXT]):
            self.state.is_speaking = True
            try:
                self._deliver_resume_context()
            finally:
                self.state.is_speaking = False

    def _deliver_resume_context(self) -> None:
        try:
            from modules import persistent_memory
            from utilities.colors import Colors
            from jarvis import jarvis_say_sync

            last = persistent_memory.get_last_session()
            if not last or not last.is_recent(hours=20):
                return

            wf = last.workflow
            if not wf or wf in ("idle", "general"):
                return

            age_h = last.age_hours()
            if age_h < 1:
                time_str = "a few minutes ago"
            elif age_h < 2:
                time_str = "about an hour ago"
            else:
                time_str = f"about {int(age_h)} hours ago"

            if last.browser_tab:
                msg = f"You were {wf} ({last.browser_tab}) {time_str}, Boss. Want to resume?"
            else:
                msg = f"You were {wf} {time_str}, Boss. Want to resume?"

            jarvis_say_sync(msg, Colors.CYAN)

            # Store the resume suggestion so JarvisEngine can seed conversation history
            try:
                import jarvis as _jarvis_mod
                _jarvis_mod._startup_resume_suggestion = msg
            except Exception:
                pass

        except Exception as exc:
            logging.debug(f"BootOrchestrator: resume context failed: {exc}")

    # ── STAGE 6: STATS ───────────────────────────────────────────────────

    def _stage_stats(self) -> None:
        """Stats are now delivered inside daily_briefing (STAGE 3). No-op."""
        pass

    def _deliver_stats(self) -> None:
        pass  # kept for compatibility

    # ── STAGE 7: CONTENT ─────────────────────────────────────────────────

    def _stage_content(self) -> None:
        """Content updates: YouTube new videos."""
        with speech_lock.held_by("Content", STAGE_TIMEOUTS[BootStage.CONTENT]):
            self.state.is_speaking = True
            try:
                self._deliver_content()
            finally:
                self.state.is_speaking = False

    def _deliver_content(self) -> None:
        try:
            from jarvis import YouTubeSubscriptions
            engine = self._engine
            if not engine:
                return
            memory = getattr(engine, "memory", None)
            if not memory or not getattr(memory, "youtube_channels", []):
                return

            new_videos = YouTubeSubscriptions.check_new_uploads(memory)
            if new_videos:
                YouTubeSubscriptions.notify_new_videos(new_videos, startup=True)
                self._wait_for_tts()
            YouTubeSubscriptions.update_memory(memory)

        except Exception as exc:
            logging.debug(f"BootOrchestrator: content delivery failed: {exc}")

    # ── STAGE 8: READY ───────────────────────────────────────────────────

    def _stage_ready(self) -> None:
        """
        Final readiness line — appears EXACTLY ONCE at the absolute end of boot.
        "Ready when you are, Boss."
        """
        with speech_lock.held_by("Ready", STAGE_TIMEOUTS[BootStage.READY]):
            self.state.is_speaking = True
            try:
                self._say_ready()
            finally:
                self.state.is_speaking = False

        bus.publish("SystemReady", {"timestamp": datetime.now().isoformat()},
                    priority=EventPriority.MEDIUM, source="boot_orchestrator")

    def _say_ready(self) -> None:
        pass  # ready line removed

    # ── STAGE 9: BACKGROUND ──────────────────────────────────────────────

    def _stage_background(self) -> None:
        """
        Activate background monitors — all silent, no speech output.
        Runs AFTER boot is fully complete (after "Ready when you are, Boss.").
        WhatsApp listener, YouTube watcher, proactive intelligence.
        """
        try:
            engine = self._engine
            memory = getattr(engine, "memory", None) if engine else None

            # Initialize Presence Engine
            try:
                from presence import PresenceManager
                if not hasattr(engine, "presence_engine") or engine.presence_engine is None:
                    if engine:
                        engine.presence_engine = PresenceManager()
                        logging.debug("BootOrchestrator: Presence Engine started.")
            except ImportError as exc:
                logging.debug(f"BootOrchestrator: Could not load Presence Engine: {exc}")

            # Initialize Operational Memory Engine
            try:
                from operational_memory import MemoryManager
                if not hasattr(engine, "operational_memory") or engine.operational_memory is None:
                    if engine:
                        engine.operational_memory = MemoryManager()
                        logging.debug("BootOrchestrator: Operational Memory Engine started.")
            except ImportError as exc:
                logging.debug(f"BootOrchestrator: Could not load Operational Memory Engine: {exc}")

            # Initialize Proactive Automation Engine
            try:
                from automation import AutomationManager
                if not hasattr(engine, "automation_engine") or engine.automation_engine is None:
                    if engine:
                        engine.automation_engine = AutomationManager()
                        logging.debug("BootOrchestrator: Proactive Automation Engine started.")
            except ImportError as exc:
                logging.debug(f"BootOrchestrator: Could not load Proactive Automation Engine: {exc}")

            # Initialize Ecosystem Health Manager
            try:
                from health import HealthManager
                if not hasattr(engine, "health_manager") or engine.health_manager is None:
                    if engine:
                        engine.health_manager = HealthManager()
                        logging.debug("BootOrchestrator: Ecosystem Health Manager started.")
            except ImportError as exc:
                logging.debug(f"BootOrchestrator: Could not load Ecosystem Health Manager: {exc}")

            # Initialize Operational Dashboard
            # (already started in the BOOTING stage so the UI is available
            # before the greeting and briefing; this is a no-op safety net)
            self._start_dashboard()

            # WhatsApp monitor — starts HERE, never during __init__
            wa = getattr(engine, "whatsapp_intelligence", None)
            if wa is not None:
                import threading as _t
                _t.Thread(
                    target=wa.monitor_loop,
                    daemon=True,
                    name="WhatsAppMonitor",
                ).start()
                logging.debug("BootOrchestrator: WhatsApp monitor started.")

            # YouTube real-time watcher
            if memory and getattr(memory, "youtube_channels", []):
                import threading as _t
                from jarvis import YouTubeSubscriptions
                _t.Thread(
                    target=YouTubeSubscriptions.youtube_watcher,
                    args=(memory,),
                    daemon=True,
                    name="YouTubeWatcher",
                ).start()
                logging.debug("BootOrchestrator: YouTube watcher started.")

            # Initialize Environment Awareness System
            try:
                from environment_awareness import EnvironmentManager
                if not hasattr(engine, "environment_awareness") or engine.environment_awareness is None:
                    if engine:
                        from jarvis import default_output_sink as _output_sink
                        engine.environment_awareness = EnvironmentManager(output=_output_sink)
                        engine.environment_awareness.start()
                        logging.debug("BootOrchestrator: Environment Awareness System started.")
            except ImportError as exc:
                logging.debug(f"BootOrchestrator: Could not load Environment Awareness System: {exc}")

            # Initialize VERONICA Cognitive Companion Subsystem
            try:
                import threading as _t
                import asyncio as _asyncio
                from veronica import orchestrator

                # Keep the loop so shutdown can stop it in an orderly way
                # instead of leaving VERONICA's tasks running into interpreter
                # teardown (which surfaced as "cannot schedule new futures after
                # shutdown" from its observation batch writes).
                _veronica_loop = _asyncio.new_event_loop()
                engine._veronica_loop = _veronica_loop

                def _boot_veronica():
                    _asyncio.set_event_loop(_veronica_loop)

                    # Set the event loop in the central event bus so async handlers run safely
                    from event_bus import bus as _central_bus
                    _central_bus.set_async_loop(_veronica_loop)

                    # Run orchestrator initialization inside the new event loop
                    try:
                        _veronica_loop.run_until_complete(orchestrator.initialize())
                    except Exception as exc:
                        logging.debug(f"BootOrchestrator: VERONICA initialization failed: {exc}")
                        return

                    try:
                        _veronica_loop.run_forever()
                    except Exception as e:
                        logging.debug(f"BootOrchestrator: VERONICA loop terminated: {e}")
                    finally:
                        try:
                            _veronica_loop.run_until_complete(orchestrator.shutdown())
                        except Exception as e:
                            logging.debug(f"BootOrchestrator: VERONICA shutdown error: {e}")

                _veronica_thread = _t.Thread(
                    target=_boot_veronica,
                    daemon=True,
                    name="VERONICACognitiveEngine",
                )
                engine._veronica_thread = _veronica_thread
                _veronica_thread.start()
                logging.debug("BootOrchestrator: VERONICA Cognitive Subsystem thread spawned.")
            except Exception as exc:
                logging.debug(f"BootOrchestrator: Could not load VERONICA Subsystem: {exc}")

        except Exception as exc:
            logging.debug(f"BootOrchestrator: background activation failed: {exc}")

        bus.publish("BackgroundSystemsActivated", {}, priority=EventPriority.LOW,
                    source="boot_orchestrator")
        bus.publish("NotificationSystemsActivated", {}, priority=EventPriority.LOW,
                    source="boot_orchestrator")
        bus.publish("AmbientSystemsActivated", {}, priority=EventPriority.LOW,
                    source="boot_orchestrator")

    # ── STAGE 10: IDLE ───────────────────────────────────────────────────

    def _stage_idle(self) -> None:
        """System fully ready — enter idle listening mode."""
        bus.publish("IdleListening", {"timestamp": datetime.now().isoformat()},
                    priority=EventPriority.LOW, source="boot_orchestrator")

    # ── Deferred Queue ────────────────────────────────────────────────────

    def _drain_deferred(self) -> None:
        """
        Deliver messages queued during boot (e.g. WhatsApp alerts, battery warnings).
        Stale messages (> 5 min old) are discarded.
        Each message is spoken fully before the next one starts.
        """
        if self._deferred_q.empty():
            return

        try:
            from jarvis import jarvis_say_sync
            from utilities.colors import Colors
        except Exception:
            return

        now = time.time()
        delivered = 0

        while not self._deferred_q.empty():
            try:
                msg: _Deferred = self._deferred_q.get_nowait()
                if now - msg.timestamp > 300:
                    logging.debug(f"BootOrchestrator: Discarded stale deferred from {msg.source}")
                    continue
                jarvis_say_sync(msg.text, msg.color)
                delivered += 1
            except queue.Empty:
                break

        if delivered:
            logging.debug(f"BootOrchestrator: Delivered {delivered} deferred messages.")


# ---------------------------------------------------------------------------
# GLOBAL SINGLETON
# ---------------------------------------------------------------------------

startup_orchestrator = StartupOrchestrator()
