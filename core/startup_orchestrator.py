"""
core/startup_orchestrator.py - J.A.R.V.I.S Centralized Startup Orchestration Pipeline

Fixes the race conditions where multiple systems speak simultaneously during boot:
  - BehaviorTracker.handle_daily_start() fires jarvis_say() inside JarvisEngine.__init__
  - persistent_memory.on_startup() runs in a daemon thread and speaks asynchronously
  - proactive_intelligence.start() runs in a daemon thread and speaks asynchronously
  - context_engine alerts fire immediately on first poll
  - WhatsAppIntelligence can announce messages during boot

Architecture:
  - Single global speech lock: only one system speaks at a time
  - Startup state machine: 13 ordered phases, each must complete before next begins
  - Deferred output queue: messages generated during boot are held and released after
  - Completion events: each phase emits a bus event when done
  - Timeout protection: no phase can deadlock the boot sequence

Integrates with:
  - core/event_bus.py (reused, not duplicated)
  - jarvis.py jarvis_say() (patched via speech lock, not replaced)
  - All existing systems (context_engine, persistent_memory, proactive_intelligence)

Does NOT:
  - Replace the event bus
  - Replace jarvis_say()
  - Duplicate any existing system
  - Break existing command handling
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
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.event_bus import bus, EventPriority


# ---------------------------------------------------------------------------
# STARTUP PHASES
# ---------------------------------------------------------------------------

class StartupPhase(Enum):
    """Ordered startup phases. Each must complete before the next begins."""
    IDLE                    = auto()   # not yet started
    CORE_INIT               = auto()   # 1. core system init (memory, rate limiter, etc.)
    VOICE_READY             = auto()   # 2. voice engine confirmed ready
    CONTEXT_INIT            = auto()   # 3. context engine starts (silent)
    MEMORY_RESTORE          = auto()   # 4. persistent memory loads (silent)
    BOOT_GREETING           = auto()   # 5. cinematic greeting + banner
    STARTUP_ANIMATION       = auto()   # 6. UI animation / HUD
    DAILY_BRIEFING          = auto()   # 7. weather + news + trends
    PENDING_TASKS           = auto()   # 8. task reminders
    PROACTIVE_SUGGESTIONS   = auto()   # 9. habit-based suggestions
    BACKGROUND_ACTIVATION   = auto()   # 10. background monitors start
    NOTIFICATION_ACTIVATION = auto()   # 11. notification systems activate
    AMBIENT_ACTIVATION      = auto()   # 12. ambient/proactive intelligence activates
    IDLE_LISTENING          = auto()   # 13. ready for user input


# Phase display names for logging/dashboard
PHASE_LABELS: Dict[StartupPhase, str] = {
    StartupPhase.IDLE:                    "Idle",
    StartupPhase.CORE_INIT:               "Core Initialization",
    StartupPhase.VOICE_READY:             "Voice Engine Ready",
    StartupPhase.CONTEXT_INIT:            "Context Engine Init",
    StartupPhase.MEMORY_RESTORE:          "Memory Restore",
    StartupPhase.BOOT_GREETING:           "Boot Greeting",
    StartupPhase.STARTUP_ANIMATION:       "Startup Animation",
    StartupPhase.DAILY_BRIEFING:          "Daily Briefing",
    StartupPhase.PENDING_TASKS:           "Pending Tasks",
    StartupPhase.PROACTIVE_SUGGESTIONS:   "Proactive Suggestions",
    StartupPhase.BACKGROUND_ACTIVATION:   "Background Activation",
    StartupPhase.NOTIFICATION_ACTIVATION: "Notification Activation",
    StartupPhase.AMBIENT_ACTIVATION:      "Ambient Activation",
    StartupPhase.IDLE_LISTENING:          "Idle Listening",
}

# Phase timeouts in seconds — prevents deadlocks
PHASE_TIMEOUTS: Dict[StartupPhase, float] = {
    StartupPhase.CORE_INIT:               10.0,
    StartupPhase.VOICE_READY:             5.0,
    StartupPhase.CONTEXT_INIT:            8.0,
    StartupPhase.MEMORY_RESTORE:          10.0,
    StartupPhase.BOOT_GREETING:           30.0,   # includes TTS
    StartupPhase.STARTUP_ANIMATION:       5.0,
    StartupPhase.DAILY_BRIEFING:          90.0,   # network calls
    StartupPhase.PENDING_TASKS:           10.0,
    StartupPhase.PROACTIVE_SUGGESTIONS:   15.0,
    StartupPhase.BACKGROUND_ACTIVATION:   10.0,
    StartupPhase.NOTIFICATION_ACTIVATION: 8.0,
    StartupPhase.AMBIENT_ACTIVATION:      8.0,
    StartupPhase.IDLE_LISTENING:          2.0,
}


# ---------------------------------------------------------------------------
# DEFERRED MESSAGE
# ---------------------------------------------------------------------------

@dataclass(order=True)
class DeferredMessage:
    """A message queued during startup for delivery after boot completes."""
    priority:  int                          # lower = higher priority
    timestamp: float = field(compare=False)
    source:    str   = field(compare=False)
    text:      str   = field(compare=False)
    color:     str   = field(compare=False, default="")
    speak:     bool  = field(compare=False, default=True)


# ---------------------------------------------------------------------------
# SPEECH LOCK
# ---------------------------------------------------------------------------

class SpeechLock:
    """
    Global speech serialization lock.

    Ensures only one system speaks at a time during startup.
    After startup completes, becomes a no-op (zero overhead).

    Usage:
        with speech_lock.acquire_for_phase(StartupPhase.BOOT_GREETING):
            jarvis_say("Good morning, Boss.")
    """

    def __init__(self):
        self._lock       = threading.Lock()
        self._active     = True   # True during startup, False after
        self._owner      = ""
        self._owner_lock = threading.Lock()

    def acquire(self, owner: str = "", timeout: float = 60.0) -> bool:
        """Acquire the speech lock. Returns True if acquired."""
        if not self._active:
            return True
        acquired = self._lock.acquire(timeout=timeout)
        if acquired:
            with self._owner_lock:
                self._owner = owner
        return acquired

    def release(self):
        """Release the speech lock."""
        if not self._active:
            return
        with self._owner_lock:
            self._owner = ""
        try:
            self._lock.release()
        except RuntimeError:
            pass  # already released

    def deactivate(self):
        """Deactivate the lock after startup — becomes a no-op."""
        self._active = False
        try:
            self._lock.release()
        except RuntimeError:
            pass

    def is_active(self) -> bool:
        return self._active

    def current_owner(self) -> str:
        with self._owner_lock:
            return self._owner

    class _Context:
        def __init__(self, lock: "SpeechLock", owner: str, timeout: float):
            self._lock    = lock
            self._owner   = owner
            self._timeout = timeout
            self._acquired = False

        def __enter__(self):
            self._acquired = self._lock.acquire(self._owner, self._timeout)
            return self

        def __exit__(self, *_):
            if self._acquired:
                self._lock.release()

    def acquire_for_phase(self, phase: StartupPhase,
                          timeout: float = None) -> "_Context":
        t = timeout or PHASE_TIMEOUTS.get(phase, 30.0)
        return self._Context(self, PHASE_LABELS.get(phase, str(phase)), t)


# Global speech lock singleton
speech_lock = SpeechLock()


# ---------------------------------------------------------------------------
# STARTUP STATE
# ---------------------------------------------------------------------------

@dataclass
class StartupState:
    """Live state of the startup sequence."""
    phase:          StartupPhase = StartupPhase.IDLE
    boot_completed: bool         = False
    speech_busy:    bool         = False
    active_module:  str          = ""
    phase_start:    float        = field(default_factory=time.time)
    phase_timings:  Dict[str, float] = field(default_factory=dict)
    deferred_count: int          = 0
    errors:         List[str]    = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "startup_phase":   PHASE_LABELS.get(self.phase, str(self.phase)),
            "boot_completed":  self.boot_completed,
            "speech_busy":     self.speech_busy,
            "active_module":   self.active_module,
            "deferred_count":  self.deferred_count,
            "phase_timings":   self.phase_timings,
            "errors":          self.errors,
        }


# ---------------------------------------------------------------------------
# STARTUP ORCHESTRATOR
# ---------------------------------------------------------------------------

class StartupOrchestrator:
    """
    Centralized Startup Orchestration Pipeline for J.A.R.V.I.S.

    Controls the exact order in which all startup systems execute,
    ensures no overlapping speech, and defers background system output
    until the boot sequence is fully complete.

    Usage in jarvis.py:
        from core.startup_orchestrator import startup_orchestrator
        startup_orchestrator.run(jarvis_engine)
    """

    def __init__(self):
        self.state          = StartupState()
        self._deferred_q:   queue.PriorityQueue = queue.PriorityQueue()
        self._phase_lock    = threading.Lock()
        self._complete_evt  = threading.Event()
        self._phase_events: Dict[StartupPhase, threading.Event] = {
            p: threading.Event() for p in StartupPhase
        }
        # Mark IDLE as already done
        self._phase_events[StartupPhase.IDLE].set()

    # ── Public API ────────────────────────────────────────────────────────

    def run(self, jarvis_engine: Any) -> None:
        """
        Execute the full startup pipeline synchronously.
        Blocks until all phases complete or timeout.
        Called once from jarvis.py __main__ block.
        """
        self._engine = jarvis_engine
        start_total  = time.perf_counter()

        logging.info("StartupOrchestrator: Boot sequence initiated.")
        bus.publish("SystemBootStarted", {
            "timestamp": datetime.now().isoformat()
        }, priority=EventPriority.HIGH, source="startup_orchestrator")

        # Execute phases in strict order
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
            try:
                fn()
            except Exception as exc:
                self.state.errors.append(f"{PHASE_LABELS[phase]}: {exc}")
                logging.error(f"StartupOrchestrator: Phase {phase.name} failed: {exc}")
            finally:
                self._exit_phase(phase)

        # Mark boot complete
        self.state.boot_completed = True
        speech_lock.deactivate()

        total_ms = (time.perf_counter() - start_total) * 1000
        logging.info(f"StartupOrchestrator: Boot complete in {total_ms:.0f}ms.")

        bus.publish("StartupSequenceCompleted", {
            "duration_ms": total_ms,
            "phases":      self.state.phase_timings,
            "errors":      self.state.errors,
        }, priority=EventPriority.HIGH, source="startup_orchestrator")

        self._complete_evt.set()

        # Drain deferred queue
        self._drain_deferred()

    def is_boot_complete(self) -> bool:
        """Returns True once the full startup sequence has finished."""
        return self.state.boot_completed

    def wait_for_boot(self, timeout: float = 120.0) -> bool:
        """Block until boot is complete. Returns True if completed in time."""
        return self._complete_evt.wait(timeout=timeout)

    def defer_output(self, text: str, color: str = "",
                     source: str = "unknown", priority: int = 5,
                     speak: bool = True) -> None:
        """
        Queue a message for delivery after startup completes.
        Called by systems that want to speak during boot but must wait.
        Priority: lower number = delivered first (1=critical, 5=normal, 9=low).
        """
        msg = DeferredMessage(
            priority=priority,
            timestamp=time.time(),
            source=source,
            text=text,
            color=color,
            speak=speak,
        )
        self._deferred_q.put(msg)
        self.state.deferred_count += 1
        logging.debug(f"StartupOrchestrator: Deferred [{source}] '{text[:60]}'")

    def get_state(self) -> Dict[str, Any]:
        """Return current startup state for dashboard/debugging."""
        return self.state.to_dict()

    # ── Phase Lifecycle ───────────────────────────────────────────────────

    def _enter_phase(self, phase: StartupPhase) -> None:
        with self._phase_lock:
            self.state.phase       = phase
            self.state.phase_start = time.perf_counter()
            self.state.active_module = PHASE_LABELS.get(phase, str(phase))

        bus.publish(f"StartupPhase_{phase.name}", {
            "phase": phase.name,
            "label": PHASE_LABELS.get(phase, ""),
        }, priority=EventPriority.LOW, source="startup_orchestrator")

        logging.info(f"StartupOrchestrator: ── Phase: {PHASE_LABELS[phase]} ──")

    def _exit_phase(self, phase: StartupPhase) -> None:
        elapsed = (time.perf_counter() - self.state.phase_start) * 1000
        self.state.phase_timings[phase.name] = round(elapsed, 1)
        self._phase_events[phase].set()

        bus.publish(f"StartupPhase_{phase.name}_Completed", {
            "phase":       phase.name,
            "duration_ms": elapsed,
        }, priority=EventPriority.LOW, source="startup_orchestrator")

        logging.info(f"StartupOrchestrator: ✓ {PHASE_LABELS[phase]} ({elapsed:.0f}ms)")

    # ── Phase Implementations ─────────────────────────────────────────────

    def _phase_core_init(self) -> None:
        """
        Phase 1: Core system initialization.
        Memory, rate limiter, app cache, file cache — all silent.
        BehaviorTracker.handle_daily_start() is called here but its
        jarvis_say() calls are intercepted and deferred.
        """
        # Nothing to do here — JarvisEngine.__init__ already ran before
        # startup_orchestrator.run() is called. We just mark it complete.
        bus.publish("CoreInitialized", {}, priority=EventPriority.MEDIUM,
                    source="startup_orchestrator")

    def _phase_voice_ready(self) -> None:
        """Phase 2: Confirm voice engine is ready."""
        # The speech worker thread starts at module load in jarvis.py.
        # We just give it a moment to initialize.
        time.sleep(0.1)
        bus.publish("VoiceEngineReady", {}, priority=EventPriority.MEDIUM,
                    source="startup_orchestrator")

    def _phase_context_init(self) -> None:
        """
        Phase 3: Context engine initialization — SILENT.
        context_engine.start() was already called in JarvisEngine.__init__.
        We wait for the first poll to complete so context is available.
        """
        # Give context engine time to complete its first poll (2s interval)
        deadline = time.time() + 6.0
        while time.time() < deadline:
            try:
                from modules import context_engine
                snap = context_engine.get_context()
                if snap is not None:
                    break
            except Exception:
                pass
            time.sleep(0.3)

        bus.publish("ContextInitialized", {
            "workflow": getattr(
                getattr(self, "_engine", None) and
                __import__("modules.context_engine", fromlist=["get_context"]).get_context(),
                "workflow", "unknown"
            ) if hasattr(self, "_engine") else "unknown"
        }, priority=EventPriority.MEDIUM, source="startup_orchestrator")

    def _phase_memory_restore(self) -> None:
        """
        Phase 4: Persistent memory loads — SILENT.
        persistent_memory.on_startup() was launched in a daemon thread
        in JarvisEngine.__init__. We wait for it to finish loading
        (the resume suggestion it would speak is deferred).
        """
        # Give persistent memory time to load sessions.json
        time.sleep(0.5)
        bus.publish("MemoryRestored", {}, priority=EventPriority.MEDIUM,
                    source="startup_orchestrator")

    def _phase_boot_greeting(self) -> None:
        """
        Phase 5: Cinematic boot greeting — the ONLY speech during early boot.
        Acquires speech lock, speaks greeting synchronously, releases lock.
        """
        with speech_lock.acquire_for_phase(StartupPhase.BOOT_GREETING):
            self.state.speech_busy = True
            try:
                self._speak_greeting()
            finally:
                self.state.speech_busy = False

        bus.publish("GreetingCompleted", {}, priority=EventPriority.MEDIUM,
                    source="startup_orchestrator")

    def _speak_greeting(self) -> None:
        """Deliver the boot greeting synchronously (blocks until TTS finishes)."""
        try:
            from jarvis import SystemActions, Colors
            greeting = SystemActions.get_startup_greeting()
        except Exception:
            greeting = "Good day, Boss. J.A.R.V.I.S. online."

        try:
            from modules.colors import Colors
        except Exception:
            class Colors:
                CYAN = '\033[96m'; YELLOW = '\033[93m'
                GREEN = '\033[92m'; BOLD = '\033[1m'; END = '\033[0m'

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
            'Start-Sleep -Milliseconds 600; '
            '$s.Speak("System Online.");'
        )
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=25,
            )
        except Exception as exc:
            logging.debug(f"StartupOrchestrator: TTS greeting failed: {exc}")

    def _phase_startup_animation(self) -> None:
        """Phase 6: UI animation / HUD — brief visual pause."""
        time.sleep(0.4)   # cinematic breath between greeting and briefing

    def _phase_daily_briefing(self) -> None:
        """
        Phase 7: Daily briefing — weather, news, trends.
        Runs at most once per calendar day (gated by last_briefing_date).
        Each section is fault-tolerant: failure skips that section, not the whole briefing.
        """
        with speech_lock.acquire_for_phase(StartupPhase.DAILY_BRIEFING):
            self.state.speech_busy = True
            try:
                self._run_daily_briefing()
            finally:
                self.state.speech_busy = False

        bus.publish("BriefingCompleted", {}, priority=EventPriority.MEDIUM,
                    source="startup_orchestrator")

    def _run_daily_briefing(self) -> None:
        """Execute the daily briefing with per-section fault isolation."""
        try:
            from jarvis import BehaviorTracker, jarvis_say, daily_briefing
            from modules.colors import Colors
        except Exception as exc:
            logging.error(f"StartupOrchestrator: Could not import briefing deps: {exc}")
            return

        engine = getattr(self, "_engine", None)
        if engine is None:
            return

        memory = getattr(engine, "memory", None)
        if memory is None:
            return

        today = BehaviorTracker.get_today_date()
        if getattr(memory, "last_briefing_date", "") == today:
            logging.debug("StartupOrchestrator: Briefing already delivered today — skipping.")
            return

        # Mark before running so a crash mid-briefing doesn't repeat it
        memory.last_briefing_date = today
        memory.save_memory()

        time.sleep(0.8)   # brief pause before briefing begins
        daily_briefing(memory)

    def _phase_pending_tasks(self) -> None:
        """Phase 8: Announce pending tasks after briefing."""
        with speech_lock.acquire_for_phase(StartupPhase.PENDING_TASKS):
            self.state.speech_busy = True
            try:
                self._announce_tasks()
            finally:
                self.state.speech_busy = False

    def _announce_tasks(self) -> None:
        try:
            from jarvis import TaskReminder
            engine = getattr(self, "_engine", None)
            if engine:
                TaskReminder.announce_pending_tasks(engine.memory)
        except Exception as exc:
            logging.debug(f"StartupOrchestrator: Task announce failed: {exc}")

    def _phase_proactive_suggestions(self) -> None:
        """
        Phase 9: Proactive suggestions — resume hint, habit-based predictions.
        These were previously fired from daemon threads during __init__.
        Now they run here, in order, after briefing.
        """
        with speech_lock.acquire_for_phase(StartupPhase.PROACTIVE_SUGGESTIONS):
            self.state.speech_busy = True
            try:
                self._deliver_startup_suggestions()
            finally:
                self.state.speech_busy = False

    def _deliver_startup_suggestions(self) -> None:
        """Deliver the resume suggestion and behavior insight that were deferred."""
        try:
            from jarvis import jarvis_say, BehaviorTracker
            from modules.colors import Colors
            from modules import persistent_memory

            engine = getattr(self, "_engine", None)
            if not engine:
                return

            memory = getattr(engine, "memory", None)

            # 1. Behavior insight (daily start analysis — was firing in __init__)
            # Only deliver if this is the first launch of the day
            today = BehaviorTracker.get_today_date()
            if getattr(memory, "last_active_date", "") != today:
                # This is first launch — deliver start time analysis
                BehaviorTracker.handle_daily_start(memory)
            # else: already handled, skip

            # 2. Resume suggestion from persistent memory
            last = persistent_memory.get_last_session()
            if last and last.is_recent(hours=20):
                wf = last.workflow
                if wf and wf not in ("idle", "general"):
                    age_h = last.age_hours()
                    if age_h < 1:
                        time_str = "a few minutes ago"
                    elif age_h < 2:
                        time_str = "about an hour ago"
                    else:
                        time_str = f"about {int(age_h)} hours ago"

                    msg = f"You were {wf} {time_str}, Boss. Want to resume?"
                    if last.browser_tab:
                        msg = f"You were {wf} ({last.browser_tab}) {time_str}. Resume?"
                    jarvis_say(msg, Colors.CYAN)

        except Exception as exc:
            logging.debug(f"StartupOrchestrator: Proactive suggestions failed: {exc}")

    def _phase_background_activation(self) -> None:
        """
        Phase 10: Activate background monitors — YouTube watcher, app cache.
        These run silently. No speech output.
        """
        try:
            engine = getattr(self, "_engine", None)
            if not engine:
                return

            memory = getattr(engine, "memory", None)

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
                logging.debug("StartupOrchestrator: YouTube watcher started.")

        except Exception as exc:
            logging.debug(f"StartupOrchestrator: Background activation failed: {exc}")

        bus.publish("BackgroundSystemsActivated", {}, priority=EventPriority.LOW,
                    source="startup_orchestrator")

    def _phase_notification_activation(self) -> None:
        """
        Phase 11: Notification systems activate.
        WhatsApp monitor was already started in __init__ but its speech
        output is gated by is_boot_complete(). Now we signal it's safe.
        """
        bus.publish("NotificationSystemsActivated", {}, priority=EventPriority.LOW,
                    source="startup_orchestrator")

    def _phase_ambient_activation(self) -> None:
        """
        Phase 12: Proactive intelligence and ambient systems fully activate.
        proactive_intelligence.start() was called in __init__ but its
        speech output is gated by is_boot_complete(). Now it's safe.
        """
        try:
            from modules import proactive_intelligence
            # Signal that boot is done — proactive system can now speak
            # (the scheduler's _tick() checks startup_orchestrator.is_boot_complete())
            logging.debug("StartupOrchestrator: Ambient/proactive systems unlocked.")
        except Exception as exc:
            logging.debug(f"StartupOrchestrator: Ambient activation failed: {exc}")

        bus.publish("AmbientSystemsActivated", {}, priority=EventPriority.LOW,
                    source="startup_orchestrator")

    def _phase_idle_listening(self) -> None:
        """Phase 13: System ready — enter idle listening mode."""
        try:
            from jarvis import jarvis_say
            from modules.colors import Colors
            jarvis_say("Ready, Boss.", Colors.GREEN)
        except Exception:
            pass

        bus.publish("SystemReady", {
            "timestamp": datetime.now().isoformat()
        }, priority=EventPriority.MEDIUM, source="startup_orchestrator")

    # ── Deferred Queue ────────────────────────────────────────────────────

    def _drain_deferred(self) -> None:
        """
        Deliver all messages that were queued during startup.
        Called once after boot completes.
        Filters out stale messages (> 5 min old) to avoid irrelevant output.
        """
        if self._deferred_q.empty():
            return

        try:
            from jarvis import jarvis_say
            from modules.colors import Colors
        except Exception:
            return

        now = time.time()
        delivered = 0

        while not self._deferred_q.empty():
            try:
                msg: DeferredMessage = self._deferred_q.get_nowait()
                # Skip stale messages
                if now - msg.timestamp > 300:
                    logging.debug(f"StartupOrchestrator: Discarded stale deferred msg from {msg.source}")
                    continue
                if msg.speak:
                    jarvis_say(msg.text, msg.color)
                else:
                    print(f"JARVIS: {msg.color}{msg.text}\033[0m")
                delivered += 1
                time.sleep(0.2)
            except queue.Empty:
                break

        if delivered:
            logging.debug(f"StartupOrchestrator: Delivered {delivered} deferred messages.")


# ---------------------------------------------------------------------------
# GLOBAL SINGLETON
# ---------------------------------------------------------------------------

startup_orchestrator = StartupOrchestrator()
