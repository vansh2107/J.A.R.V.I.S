"""
core/self_healing.py - J.A.R.V.I.S Self-Healing Infrastructure

Provides autonomous recovery, resource monitoring, state snapshots,
and intelligent retry logic for all background services.

Architecture:
  - ServiceDescriptor / ServiceHealth  — service registry data
  - RecoveryLevel (Enum)               — escalating recovery tiers
  - Watchdog                           — daemon thread monitor + restarter
  - RetryExecutor                      — exponential-backoff retry helper
  - StateSnapshot                      — crash-recovery state persistence
  - ResourceGuard                      — CPU/RAM threshold monitor
  - SelfHealingEngine                  — main orchestrator (singleton)

Module-level exports:
  healing_engine  — SelfHealingEngine singleton
  start(engine)   — start all monitoring
  stop()          — graceful shutdown
  register_service(descriptor)
  get_status()
  execute_with_retry(fn, *args, **kwargs)
  heartbeat(name)
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.event_bus import bus, EventPriority

# ---------------------------------------------------------------------------
# SNAPSHOT FILE PATH
# ---------------------------------------------------------------------------

_SNAPSHOT_FILE = os.path.join("logs", "snapshots.json")
_SNAPSHOT_MAX  = 50


# ---------------------------------------------------------------------------
# DATA CLASSES
# ---------------------------------------------------------------------------

@dataclass
class ServiceDescriptor:
    """Describes a monitored daemon service."""
    name:           str
    thread_factory: Callable[[], threading.Thread]
    health_check:   Optional[Callable[[], bool]] = None
    restart_delay:  float = 2.0
    max_restarts:   int   = 5
    restart_window: float = 300.0   # seconds


@dataclass
class ServiceHealth:
    """Runtime health state for a monitored service."""
    name:                str
    status:              str   = "healthy"   # healthy | degraded | dead
    restart_count:       int   = 0
    last_restart:        float = 0.0
    last_seen_alive:     float = field(default_factory=time.time)
    consecutive_failures: int  = 0
    error_log:           List[str] = field(default_factory=list)

    def add_error(self, msg: str) -> None:
        """Append to error log, capped at 20 entries."""
        self.error_log.append(f"[{time.strftime('%H:%M:%S')}] {msg}")
        if len(self.error_log) > 20:
            self.error_log = self.error_log[-20:]


# ---------------------------------------------------------------------------
# RECOVERY LEVEL
# ---------------------------------------------------------------------------

class RecoveryLevel(Enum):
    SILENT      = 1
    LOG_WARNING = 2
    NOTIFY_USER = 3
    SAFE_MODE   = 4
    CRITICAL    = 5


# ---------------------------------------------------------------------------
# WATCHDOG
# ---------------------------------------------------------------------------

class Watchdog:
    """
    Monitors registered daemon threads and restarts them when they die.
    Escalates recovery level based on restart history.
    """

    _MONITOR_INTERVAL = 5.0   # seconds between health checks

    def __init__(self):
        self._descriptors: Dict[str, ServiceDescriptor] = {}
        self._health:      Dict[str, ServiceHealth]     = {}
        self._threads:     Dict[str, threading.Thread]  = {}
        self._lock         = threading.Lock()
        self._stop_evt     = threading.Event()
        self._monitor_thread: Optional[threading.Thread] = None
        # Callback invoked when recovery level reaches NOTIFY_USER or above
        self._on_recovery_notify: Optional[Callable[[str, RecoveryLevel], None]] = None

    # ── Public API ────────────────────────────────────────────────────────

    def register(self, descriptor: ServiceDescriptor) -> None:
        """Register a service for watchdog monitoring."""
        with self._lock:
            self._descriptors[descriptor.name] = descriptor
            self._health[descriptor.name] = ServiceHealth(
                name=descriptor.name,
                last_seen_alive=time.time(),
            )
        logging.debug(f"Watchdog: registered service '{descriptor.name}'")

    def heartbeat(self, name: str) -> None:
        """A service calls this to signal it is alive."""
        with self._lock:
            if name in self._health:
                self._health[name].last_seen_alive = time.time()
                self._health[name].consecutive_failures = 0
                if self._health[name].status == "degraded":
                    self._health[name].status = "healthy"

    def start(self) -> None:
        """Start the background monitor loop."""
        if self._monitor_thread and self._monitor_thread.is_alive():
            return
        self._stop_evt.clear()
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            daemon=True,
            name="Watchdog.Monitor",
        )
        self._monitor_thread.start()
        logging.debug("Watchdog: monitor loop started")

    def stop(self) -> None:
        """Stop the monitor loop."""
        self._stop_evt.set()
        if self._monitor_thread:
            self._monitor_thread.join(timeout=10)

    def get_health_report(self) -> Dict[str, Any]:
        """Return a snapshot of all service health states."""
        with self._lock:
            return {
                name: {
                    "status":               h.status,
                    "restart_count":        h.restart_count,
                    "last_restart":         h.last_restart,
                    "last_seen_alive":      h.last_seen_alive,
                    "consecutive_failures": h.consecutive_failures,
                    "error_log":            list(h.error_log),
                }
                for name, h in self._health.items()
            }

    # ── Internal ──────────────────────────────────────────────────────────

    def _monitor_loop(self) -> None:
        while not self._stop_evt.is_set():
            try:
                self._check_all()
            except Exception as exc:
                logging.error(f"Watchdog._monitor_loop error: {exc}")
            self._stop_evt.wait(self._MONITOR_INTERVAL)

    def _check_all(self) -> None:
        with self._lock:
            names = list(self._descriptors.keys())

        for name in names:
            try:
                self._check_service(name)
            except Exception as exc:
                logging.error(f"Watchdog: error checking '{name}': {exc}")

    def _check_service(self, name: str) -> None:
        with self._lock:
            descriptor = self._descriptors.get(name)
            health     = self._health.get(name)
            thread     = self._threads.get(name)

        if descriptor is None or health is None:
            return

        alive = thread is not None and thread.is_alive()

        # Run optional health_check callable
        if alive and descriptor.health_check is not None:
            try:
                alive = descriptor.health_check()
            except Exception as exc:
                logging.warning(f"Watchdog: health_check for '{name}' raised: {exc}")
                alive = False

        if alive:
            with self._lock:
                health.last_seen_alive = time.time()
                health.consecutive_failures = 0
                if health.status == "degraded":
                    health.status = "healthy"
            return

        # Service is not alive
        with self._lock:
            health.consecutive_failures += 1
            health.status = "degraded" if health.consecutive_failures < 3 else "dead"

        logging.warning(
            f"Watchdog: '{name}' is not alive "
            f"(failures={health.consecutive_failures})"
        )

        self._attempt_restart(name)

    def _attempt_restart(self, name: str) -> None:
        with self._lock:
            descriptor = self._descriptors.get(name)
            health     = self._health.get(name)

        if descriptor is None or health is None:
            return

        # Enforce restart window: count restarts within the window
        now = time.time()
        window_start = now - descriptor.restart_window
        if health.last_restart > window_start:
            # Still within the window — check max_restarts
            if health.restart_count >= descriptor.max_restarts:
                level = RecoveryLevel.CRITICAL
                if health.status != "dead":
                    with self._lock:
                        health.status = "dead"
                    health.add_error(
                        f"Max restarts ({descriptor.max_restarts}) reached within "
                        f"{descriptor.restart_window}s window. Giving up."
                    )
                    logging.critical(
                        f"Watchdog: '{name}' exceeded max restarts. "
                        f"Stopping recovery attempts."
                    )
                    bus.publish(
                        "RecoveryFailed",
                        {"service": name, "reason": "max_restarts_exceeded",
                         "restart_count": health.restart_count},
                        priority=EventPriority.CRITICAL,
                        source="watchdog",
                    )
                    if self._on_recovery_notify:
                        self._on_recovery_notify(name, level)
                return
        else:
            # Window has expired — reset counter
            with self._lock:
                health.restart_count = 0

        level = self._get_recovery_level(health)

        # Log according to level
        if level == RecoveryLevel.LOG_WARNING:
            logging.warning(f"Watchdog: restarting '{name}' (attempt {health.restart_count + 1})")
        elif level in (RecoveryLevel.NOTIFY_USER, RecoveryLevel.SAFE_MODE, RecoveryLevel.CRITICAL):
            logging.error(
                f"Watchdog: restarting '{name}' at level {level.name} "
                f"(attempt {health.restart_count + 1})"
            )
        else:
            logging.debug(f"Watchdog: silently restarting '{name}'")

        # Publish RecoveryStarted
        bus.publish(
            "RecoveryStarted",
            {"service": name, "level": level.name,
             "restart_count": health.restart_count + 1},
            priority=EventPriority.HIGH,
            source="watchdog",
        )

        # Honour restart_delay
        if descriptor.restart_delay > 0:
            time.sleep(descriptor.restart_delay)

        # Attempt to create and start a new thread
        try:
            new_thread = descriptor.thread_factory()
            new_thread.daemon = True
            new_thread.start()

            with self._lock:
                self._threads[name] = new_thread
                health.restart_count += 1
                health.last_restart   = time.time()
                health.status         = "healthy"
                health.consecutive_failures = 0

            health.add_error(f"Restarted successfully (attempt {health.restart_count})")
            logging.info(f"Watchdog: '{name}' restarted successfully.")

            bus.publish(
                "RecoverySucceeded",
                {"service": name, "level": level.name,
                 "restart_count": health.restart_count},
                priority=EventPriority.MEDIUM,
                source="watchdog",
            )

            # Notify user / activate safe mode if level warrants it
            if self._on_recovery_notify and level.value >= RecoveryLevel.NOTIFY_USER.value:
                self._on_recovery_notify(name, level)

        except Exception as exc:
            health.add_error(f"Restart failed: {exc}")
            with self._lock:
                health.status = "dead"
            logging.error(f"Watchdog: failed to restart '{name}': {exc}")

            bus.publish(
                "RecoveryFailed",
                {"service": name, "reason": str(exc),
                 "restart_count": health.restart_count},
                priority=EventPriority.HIGH,
                source="watchdog",
            )

    def _get_recovery_level(self, health: ServiceHealth) -> RecoveryLevel:
        """Determine recovery level based on restart_count."""
        rc = health.restart_count
        if rc <= 1:
            return RecoveryLevel.SILENT
        elif rc == 2:
            return RecoveryLevel.LOG_WARNING
        elif rc == 3:
            return RecoveryLevel.NOTIFY_USER
        elif rc == 4:
            return RecoveryLevel.SAFE_MODE
        else:
            return RecoveryLevel.CRITICAL

    def set_thread(self, name: str, thread: threading.Thread) -> None:
        """Register the initial thread object for a service."""
        with self._lock:
            self._threads[name] = thread


# ---------------------------------------------------------------------------
# RETRY EXECUTOR
# ---------------------------------------------------------------------------

class RetryExecutor:
    """
    Executes a callable with exponential backoff retry logic.
    All methods are static — no instance state required.
    """

    @staticmethod
    def execute(
        fn: Callable,
        *args: Any,
        max_retries: int   = 3,
        base_delay:  float = 1.0,
        max_delay:   float = 30.0,
        label:       str   = "",
        **kwargs: Any,
    ) -> Tuple[bool, Any, int]:
        """
        Execute fn(*args, **kwargs) with exponential backoff.

        Returns:
            (success: bool, result: Any, attempts: int)
            On failure, result is the last exception raised.
        """
        tag = f"[{label}] " if label else ""
        last_exc: Optional[Exception] = None

        for attempt in range(1, max_retries + 2):   # +1 for the initial try
            try:
                result = fn(*args, **kwargs)
                if attempt > 1:
                    logging.info(
                        f"RetryExecutor: {tag}succeeded on attempt {attempt}"
                    )
                return True, result, attempt
            except Exception as exc:
                last_exc = exc
                if attempt <= max_retries:
                    delay = min(base_delay * (2 ** (attempt - 1)), max_delay)
                    logging.warning(
                        f"RetryExecutor: {tag}attempt {attempt} failed "
                        f"({exc}). Retrying in {delay:.1f}s…"
                    )
                    time.sleep(delay)
                else:
                    logging.error(
                        f"RetryExecutor: {tag}all {max_retries + 1} attempts "
                        f"failed. Last error: {exc}"
                    )

        return False, last_exc, max_retries + 1


# ---------------------------------------------------------------------------
# STATE SNAPSHOT
# ---------------------------------------------------------------------------

class StateSnapshot:
    """
    Persists arbitrary state dicts to logs/snapshots.json for crash recovery.
    Thread-safe. Keeps only the last _SNAPSHOT_MAX entries.
    """

    def __init__(self, path: str = _SNAPSHOT_FILE):
        self._path = path
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(self._path), exist_ok=True)

    # ── Public API ────────────────────────────────────────────────────────

    def save(self, key: str, state: dict) -> None:
        """Persist state under key. Overwrites any existing entry for key."""
        with self._lock:
            data = self._read_raw()
            data[key] = {"state": state, "timestamp": time.time()}
            self._prune_data(data)
            self._write_raw(data)
        logging.debug(f"StateSnapshot: saved '{key}'")

    def load(self, key: str) -> Optional[dict]:
        """Return the saved state for key, or None if not found."""
        with self._lock:
            data = self._read_raw()
        entry = data.get(key)
        if entry is None:
            return None
        return entry.get("state")

    def clear(self, key: str) -> None:
        """Remove the snapshot for key."""
        with self._lock:
            data = self._read_raw()
            if key in data:
                del data[key]
                self._write_raw(data)
        logging.debug(f"StateSnapshot: cleared '{key}'")

    def _prune(self) -> None:
        """Public prune — acquires lock and delegates."""
        with self._lock:
            data = self._read_raw()
            self._prune_data(data)
            self._write_raw(data)

    # ── Internal ──────────────────────────────────────────────────────────

    def _prune_data(self, data: dict) -> None:
        """Keep only the most recent _SNAPSHOT_MAX entries (mutates data in-place)."""
        if len(data) <= _SNAPSHOT_MAX:
            return
        # Sort by timestamp ascending, drop oldest
        sorted_keys = sorted(
            data.keys(),
            key=lambda k: data[k].get("timestamp", 0.0),
        )
        for old_key in sorted_keys[: len(data) - _SNAPSHOT_MAX]:
            del data[old_key]

    def _read_raw(self) -> dict:
        """Read the snapshot file. Returns empty dict on any error."""
        if not os.path.exists(self._path):
            return {}
        try:
            with open(self._path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception as exc:
            logging.warning(f"StateSnapshot: could not read '{self._path}': {exc}")
            return {}

    def _write_raw(self, data: dict) -> None:
        """Write data to the snapshot file atomically (write-then-rename)."""
        tmp = self._path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
            os.replace(tmp, self._path)
        except Exception as exc:
            logging.error(f"StateSnapshot: write failed: {exc}")
            try:
                os.remove(tmp)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# RESOURCE GUARD
# ---------------------------------------------------------------------------

class ResourceGuard:
    """
    Monitors CPU and RAM usage. Publishes ResourceWarning events and
    triggers safe mode when thresholds are exceeded for consecutive checks.
    """

    _CPU_THRESHOLD  = 85.0   # % — degraded after 3 consecutive checks above this
    _RAM_THRESHOLD  = 88.0   # % — degraded immediately above this
    _LOOP_INTERVAL  = 30.0   # seconds between checks
    _CPU_CONSEC_REQ = 3      # consecutive high-CPU checks before degraded

    def __init__(self):
        self._cpu_high_streak: int  = 0
        self._degraded:        bool = False
        self._degraded_streak: int  = 0   # consecutive degraded checks
        self._stop_evt         = threading.Event()
        self._loop_thread: Optional[threading.Thread] = None
        # Injected by SelfHealingEngine to trigger safe mode
        self._on_degraded:  Optional[Callable[[bool], None]] = None

    # ── Public API ────────────────────────────────────────────────────────

    def check(self) -> Dict[str, Any]:
        """
        Perform a single resource check.
        Returns {"cpu": float, "ram": float, "safe": bool, "degraded": bool}
        """
        try:
            import psutil
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
        except Exception as exc:
            logging.warning(f"ResourceGuard.check: psutil error: {exc}")
            return {"cpu": 0.0, "ram": 0.0, "safe": True, "degraded": False}

        # CPU streak tracking
        if cpu > self._CPU_THRESHOLD:
            self._cpu_high_streak += 1
        else:
            self._cpu_high_streak = 0

        cpu_degraded = self._cpu_high_streak >= self._CPU_CONSEC_REQ
        ram_degraded = ram > self._RAM_THRESHOLD
        degraded     = cpu_degraded or ram_degraded

        return {
            "cpu":      round(cpu, 1),
            "ram":      round(ram, 1),
            "safe":     not degraded,
            "degraded": degraded,
        }

    def start(self) -> None:
        """Start the background resource monitoring loop."""
        if self._loop_thread and self._loop_thread.is_alive():
            return
        self._stop_evt.clear()
        self._loop_thread = threading.Thread(
            target=self._loop,
            daemon=True,
            name="ResourceGuard.Loop",
        )
        self._loop_thread.start()
        logging.debug("ResourceGuard: monitoring loop started")

    def stop(self) -> None:
        """Stop the monitoring loop."""
        self._stop_evt.set()
        if self._loop_thread:
            self._loop_thread.join(timeout=10)

    # ── Internal ──────────────────────────────────────────────────────────

    def _loop(self) -> None:
        while not self._stop_evt.is_set():
            try:
                self._tick()
            except Exception as exc:
                logging.error(f"ResourceGuard._loop error: {exc}")
            self._stop_evt.wait(self._LOOP_INTERVAL)

    def _tick(self) -> None:
        result = self.check()

        if result["degraded"]:
            self._degraded_streak += 1
            logging.warning(
                f"ResourceGuard: degraded state "
                f"(cpu={result['cpu']}%, ram={result['ram']}%, "
                f"streak={self._degraded_streak})"
            )
            bus.publish(
                "ResourceWarning",
                {
                    "cpu":     result["cpu"],
                    "ram":     result["ram"],
                    "streak":  self._degraded_streak,
                },
                priority=EventPriority.HIGH,
                source="resource_guard",
            )

            # Trigger safe mode after 2 consecutive degraded checks
            if self._degraded_streak >= 2 and not self._degraded:
                self._degraded = True
                if self._on_degraded:
                    self._on_degraded(True)

        else:
            if self._degraded:
                # Resources have recovered
                self._degraded = False
                self._degraded_streak = 0
                logging.info("ResourceGuard: resources recovered — exiting degraded state")
                if self._on_degraded:
                    self._on_degraded(False)
            else:
                self._degraded_streak = 0


# ---------------------------------------------------------------------------
# SELF-HEALING ENGINE  (main orchestrator)
# ---------------------------------------------------------------------------

class SelfHealingEngine:
    """
    Central orchestrator for all self-healing infrastructure.

    Owns:
      - Watchdog          — thread liveness monitoring + restart
      - RetryExecutor     — exponential-backoff retry helper
      - StateSnapshot     — crash-recovery state persistence
      - ResourceGuard     — CPU/RAM threshold monitoring

    Wires into core/event_bus.bus for system lifecycle events.
    """

    def __init__(self):
        self.watchdog       = Watchdog()
        self.retry          = RetryExecutor()
        self.snapshot       = StateSnapshot()
        self.resource_guard = ResourceGuard()

        self._jarvis_engine: Any  = None
        self._safe_mode:     bool = False
        self._safe_mode_notified: bool = False
        self._running:       bool = False
        self._lock           = threading.Lock()

        # Wire ResourceGuard callback
        self.resource_guard._on_degraded = self._on_resource_state_change

        # Wire Watchdog recovery notification callback
        self.watchdog._on_recovery_notify = self._on_watchdog_recovery

    # ── Lifecycle ─────────────────────────────────────────────────────────

    def start(self, jarvis_engine: Any = None) -> None:
        """Start all monitoring subsystems and wire event subscriptions."""
        if self._running:
            return
        self._running = True
        self._jarvis_engine = jarvis_engine

        self.watchdog.start()
        self.resource_guard.start()
        self._wire_events()

        logging.info("SelfHealingEngine: started")

    def stop(self) -> None:
        """Graceful shutdown of all monitoring subsystems."""
        if not self._running:
            return
        self._running = False

        self.watchdog.stop()
        self.resource_guard.stop()

        logging.info("SelfHealingEngine: stopped")

    # ── Service Registration ───────────────────────────────────────────────

    def register_service(self, descriptor: ServiceDescriptor) -> None:
        """Register a service descriptor with the watchdog."""
        self.watchdog.register(descriptor)

    # ── Event Wiring ──────────────────────────────────────────────────────

    def _wire_events(self) -> None:
        """Subscribe to core event bus lifecycle events."""
        try:
            bus.subscribe("SystemBootStarted",          self._on_boot_started)
            bus.subscribe("BackgroundSystemsActivated", self._on_background_activated)
            bus.subscribe("StartupSequenceCompleted",   self._on_boot_complete)
            logging.debug("SelfHealingEngine: event subscriptions wired")
        except Exception as exc:
            logging.error(f"SelfHealingEngine._wire_events: {exc}")

        # Also subscribe to context_engine's separate bus for resource events
        try:
            from modules import context_engine as _ce
            _ce.bus.subscribe("BatteryCritical", self._on_battery_critical)
        except Exception as exc:
            logging.debug(f"SelfHealingEngine: context_engine bus wire failed: {exc}")

    # ── Boot Event Handlers ────────────────────────────────────────────────

    def _on_boot_started(self, event: Any) -> None:
        logging.debug("SelfHealingEngine: boot started — monitoring active")

    def _on_background_activated(self, event: Any) -> None:
        """Background systems are up — register JARVIS services now."""
        logging.debug("SelfHealingEngine: background systems activated")
        if self._jarvis_engine is not None:
            self._register_jarvis_services(self._jarvis_engine)

    def _on_boot_complete(self, event: Any) -> None:
        """Full boot complete — register services if not already done."""
        logging.info("SelfHealingEngine: boot complete — self-healing fully active")
        if self._jarvis_engine is not None:
            self._register_jarvis_services(self._jarvis_engine)

    def _on_battery_critical(self, event: str, data: Any) -> None:
        """Forward battery critical events to the user if boot is complete."""
        try:
            from core.startup_orchestrator import startup_orchestrator
            if not startup_orchestrator.is_boot_complete():
                return
        except Exception:
            return
        pct = (data or {}).get("battery", "?")
        self._notify_user(
            f"Battery is critically low at {pct}%, Boss. Please plug in."
        )

    # ── JARVIS Service Registration ────────────────────────────────────────

    def _register_jarvis_services(self, engine: Any) -> None:
        """
        Register all known JARVIS background services with the watchdog.
        Called once after boot completes.
        """
        services: List[ServiceDescriptor] = []

        # ── ContextEngine ────────────────────────────────────────────────
        try:
            from modules import context_engine as _ce

            def _context_factory() -> threading.Thread:
                t = threading.Thread(
                    target=_ce._engine._loop,
                    daemon=True,
                    name="ContextEngine",
                )
                return t

            def _context_health() -> bool:
                snap = _ce.get_context()
                if snap is None:
                    return False
                # Healthy if last snapshot is less than 10s old
                try:
                    from datetime import datetime as _dt
                    ts = snap.timestamp
                    if ts:
                        age = (
                            _dt.now() - _dt.fromisoformat(ts)
                        ).total_seconds()
                        return age < 10.0
                except Exception:
                    pass
                return True

            # Find the running ContextEngine thread
            ce_thread = _ce._engine._thread
            desc = ServiceDescriptor(
                name="ContextEngine",
                thread_factory=_context_factory,
                health_check=_context_health,
                restart_delay=2.0,
                max_restarts=5,
                restart_window=300.0,
            )
            services.append(desc)
            if ce_thread:
                self.watchdog.set_thread("ContextEngine", ce_thread)

        except Exception as exc:
            logging.warning(f"SelfHealingEngine: could not register ContextEngine: {exc}")

        # ── ProactiveIntelligence ────────────────────────────────────────
        try:
            from modules import proactive_intelligence as _pi

            def _proactive_factory() -> threading.Thread:
                sched = _pi._scheduler
                if sched is None:
                    raise RuntimeError("ProactiveScheduler not initialised")
                t = threading.Thread(
                    target=sched._loop,
                    daemon=True,
                    name="ProactiveIntelligence",
                )
                return t

            def _proactive_health() -> bool:
                sched = _pi._scheduler
                if sched is None:
                    return False
                t = getattr(sched, "_thread", None)
                return t is not None and t.is_alive()

            desc = ServiceDescriptor(
                name="ProactiveIntelligence",
                thread_factory=_proactive_factory,
                health_check=_proactive_health,
                restart_delay=3.0,
                max_restarts=5,
                restart_window=300.0,
            )
            services.append(desc)
            sched = _pi._scheduler
            if sched and sched._thread:
                self.watchdog.set_thread("ProactiveIntelligence", sched._thread)

        except Exception as exc:
            logging.warning(
                f"SelfHealingEngine: could not register ProactiveIntelligence: {exc}"
            )

        # ── WhatsAppMonitor ──────────────────────────────────────────────
        try:
            wa = getattr(engine, "whatsapp_intelligence", None)
            if wa is not None:

                def _wa_factory() -> threading.Thread:
                    _wa = getattr(self._jarvis_engine, "whatsapp_intelligence", None)
                    if _wa is None:
                        raise RuntimeError("WhatsApp intelligence not available")
                    t = threading.Thread(
                        target=_wa.monitor_loop,
                        daemon=True,
                        name="WhatsAppMonitor",
                    )
                    return t

                desc = ServiceDescriptor(
                    name="WhatsAppMonitor",
                    thread_factory=_wa_factory,
                    restart_delay=5.0,
                    max_restarts=3,
                    restart_window=300.0,
                )
                services.append(desc)

                # Find the running WhatsApp thread by name
                for t in threading.enumerate():
                    if t.name == "WhatsAppMonitor":
                        self.watchdog.set_thread("WhatsAppMonitor", t)
                        break

        except Exception as exc:
            logging.warning(
                f"SelfHealingEngine: could not register WhatsAppMonitor: {exc}"
            )

        # ── YouTubeWatcher ───────────────────────────────────────────────
        try:
            memory = getattr(engine, "memory", None)
            if memory and getattr(memory, "youtube_channels", []):

                def _yt_factory() -> threading.Thread:
                    from jarvis import YouTubeSubscriptions  # lazy import
                    _mem = getattr(self._jarvis_engine, "memory", None)
                    if _mem is None:
                        raise RuntimeError("JarvisEngine memory not available")
                    t = threading.Thread(
                        target=YouTubeSubscriptions.youtube_watcher,
                        args=(_mem,),
                        daemon=True,
                        name="YouTubeWatcher",
                    )
                    return t

                desc = ServiceDescriptor(
                    name="YouTubeWatcher",
                    thread_factory=_yt_factory,
                    restart_delay=5.0,
                    max_restarts=3,
                    restart_window=300.0,
                )
                services.append(desc)

                for t in threading.enumerate():
                    if t.name == "YouTubeWatcher":
                        self.watchdog.set_thread("YouTubeWatcher", t)
                        break

        except Exception as exc:
            logging.warning(
                f"SelfHealingEngine: could not register YouTubeWatcher: {exc}"
            )

        # Register all collected descriptors
        for desc in services:
            self.watchdog.register(desc)

        logging.info(
            f"SelfHealingEngine: registered {len(services)} services with watchdog"
        )

    # ── Watchdog Recovery Callback ─────────────────────────────────────────

    def _on_watchdog_recovery(self, name: str, level: RecoveryLevel) -> None:
        """Called by Watchdog when a service recovery reaches NOTIFY_USER or above."""
        try:
            from core.startup_orchestrator import startup_orchestrator
            if not startup_orchestrator.is_boot_complete():
                return
        except Exception:
            return

        if level == RecoveryLevel.NOTIFY_USER:
            self._notify_user(
                f"I had to restart the {name} service, Boss. Everything should be fine."
            )
        elif level == RecoveryLevel.SAFE_MODE:
            self._activate_safe_mode(
                f"The {name} service keeps crashing, Boss. "
                "Activating safe mode to protect system stability."
            )
        elif level == RecoveryLevel.CRITICAL:
            bus.publish(
                "AgentUnresponsive",
                {"service": name, "level": level.name},
                priority=EventPriority.CRITICAL,
                source="self_healing",
            )
            self._notify_user(
                f"Critical: the {name} service has failed repeatedly and I've stopped "
                "trying to restart it, Boss. Manual intervention may be needed."
            )

    # ── Resource State Change ──────────────────────────────────────────────

    def _on_resource_state_change(self, is_degraded: bool) -> None:
        """Called by ResourceGuard when degraded state changes."""
        if is_degraded:
            self._activate_safe_mode(
                "System resources are strained. "
                "Reducing background activity, Boss."
            )
        else:
            self._deactivate_safe_mode()

    # ── Safe Mode ─────────────────────────────────────────────────────────

    def _activate_safe_mode(self, message: str) -> None:
        """Enter safe mode: slow down non-critical services, notify user once."""
        with self._lock:
            if self._safe_mode:
                return
            self._safe_mode = True
            self._safe_mode_notified = False

        logging.warning(f"SelfHealingEngine: SAFE MODE activated — {message}")

        bus.publish(
            "SafeModeActivated",
            {"reason": message},
            priority=EventPriority.HIGH,
            source="self_healing",
        )
        bus.publish(
            "SystemDegraded",
            {"reason": message},
            priority=EventPriority.HIGH,
            source="self_healing",
        )

        # Slow down ProactiveIntelligence polling to 30s
        try:
            from modules import proactive_intelligence as _pi
            sched = _pi._scheduler
            if sched is not None:
                sched._POLL_INTERVAL = 30.0
                logging.debug(
                    "SelfHealingEngine: ProactiveIntelligence poll slowed to 30s"
                )
        except Exception as exc:
            logging.debug(f"SelfHealingEngine: could not slow ProactiveIntelligence: {exc}")

        # Notify user once
        with self._lock:
            if not self._safe_mode_notified:
                self._safe_mode_notified = True
                self._notify_user(message)

    def _deactivate_safe_mode(self) -> None:
        """Exit safe mode: restore normal polling, notify user."""
        with self._lock:
            if not self._safe_mode:
                return
            self._safe_mode = False

        logging.info("SelfHealingEngine: safe mode deactivated — resources recovered")

        # Restore ProactiveIntelligence polling to 10s
        try:
            from modules import proactive_intelligence as _pi
            sched = _pi._scheduler
            if sched is not None:
                sched._POLL_INTERVAL = 10.0
                logging.debug(
                    "SelfHealingEngine: ProactiveIntelligence poll restored to 10s"
                )
        except Exception as exc:
            logging.debug(
                f"SelfHealingEngine: could not restore ProactiveIntelligence: {exc}"
            )

        self._notify_user(
            "System resources have recovered. Resuming normal operation, Boss."
        )

    # ── User Notification ──────────────────────────────────────────────────

    def _notify_user(self, message: str) -> None:
        """
        Deliver a message to the user via jarvis_say if available,
        otherwise fall back to logging. Gated by boot completion.
        """
        try:
            from core.startup_orchestrator import startup_orchestrator
            if not startup_orchestrator.is_boot_complete():
                logging.info(f"SelfHealingEngine (deferred): {message}")
                return
        except Exception:
            pass

        try:
            from jarvis import jarvis_say  # lazy import — avoids circular dependency
            jarvis_say(message)
        except Exception:
            logging.warning(f"SelfHealingEngine [notify]: {message}")

    # ── Public Helpers ─────────────────────────────────────────────────────

    def execute_with_retry(
        self,
        fn: Callable,
        *args: Any,
        label: str = "",
        **kwargs: Any,
    ) -> Tuple[bool, Any, int]:
        """Delegate to RetryExecutor.execute with forwarded kwargs."""
        max_retries = kwargs.pop("max_retries", 3)
        base_delay  = kwargs.pop("base_delay",  1.0)
        max_delay   = kwargs.pop("max_delay",   30.0)
        return RetryExecutor.execute(
            fn, *args,
            max_retries=max_retries,
            base_delay=base_delay,
            max_delay=max_delay,
            label=label,
            **kwargs,
        )

    def get_status(self) -> Dict[str, Any]:
        """Return full health status of all subsystems."""
        resource = self.resource_guard.check()
        return {
            "safe_mode":      self._safe_mode,
            "running":        self._running,
            "services":       self.watchdog.get_health_report(),
            "resources": {
                "cpu":      resource["cpu"],
                "ram":      resource["ram"],
                "safe":     resource["safe"],
                "degraded": resource["degraded"],
            },
        }


# ---------------------------------------------------------------------------
# MODULE-LEVEL SINGLETON + CONVENIENCE EXPORTS
# ---------------------------------------------------------------------------

healing_engine = SelfHealingEngine()


def start(engine: Any = None) -> None:
    """Start the self-healing engine. Pass the JarvisEngine instance if available."""
    healing_engine.start(jarvis_engine=engine)


def stop() -> None:
    """Gracefully stop all self-healing monitoring."""
    healing_engine.stop()


def register_service(descriptor: ServiceDescriptor) -> None:
    """Register a service descriptor with the global watchdog."""
    healing_engine.register_service(descriptor)


def get_status() -> Dict[str, Any]:
    """Return the full health status dict."""
    return healing_engine.get_status()


def execute_with_retry(
    fn: Callable,
    *args: Any,
    label: str = "",
    **kwargs: Any,
) -> Tuple[bool, Any, int]:
    """Execute fn with exponential-backoff retry via the global engine."""
    return healing_engine.execute_with_retry(fn, *args, label=label, **kwargs)


def heartbeat(name: str) -> None:
    """Signal that a named service is alive."""
    healing_engine.watchdog.heartbeat(name)
