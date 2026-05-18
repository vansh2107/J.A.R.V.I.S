"""
core/lifecycle_manager.py — Centralized Lifecycle & Watchdog Manager
─────────────────────────────────────────────────────────────────────────────
Thread-safely coordinates the boot, operational heartbeat, watchdog tracking,
and graceful shutdown sequences of the J.A.R.V.I.S + VERONICA ecosystem.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any, Callable, List, Optional
from core.loop_manager import CentralLoopManager

log = logging.getLogger("jarvis.lifecycle")


class LifecycleManager:
    """
    Orchestrates startup routines, active watchdog heartbeats, and safe,
    structured shutdown phases across all subsystems.
    """

    _shutdown_callbacks: List[Callable[[], Any]] = []
    _lock = threading.Lock()
    _running = False
    _watchdog_thread: Optional[threading.Thread] = None
    _shutdown_event = threading.Event()

    @classmethod
    def register_shutdown_hook(cls, callback: Callable[[], Any]) -> None:
        """Register a callback to run synchronously during ecosystem shutdown."""
        with cls._lock:
            cls._shutdown_callbacks.append(callback)
            log.debug(f"Lifecycle: Registered shutdown callback: {callback.__name__ if hasattr(callback, '__name__') else callback}")

    @classmethod
    def start_heartbeat_watchdog(cls) -> None:
        """Start the background watchdog thread to monitor system responsiveness."""
        with cls._lock:
            if cls._running:
                return
            cls._running = True
            cls._shutdown_event.clear()
            cls._watchdog_thread = threading.Thread(
                target=cls._watchdog_loop,
                daemon=True,
                name="EcosystemWatchdog"
            )
            cls._watchdog_thread.start()
            log.info("Lifecycle: Thread-safe heartbeat watchdog thread active.")

    @classmethod
    def stop_heartbeat_watchdog(cls) -> None:
        """Stop the background watchdog monitor thread."""
        with cls._lock:
            cls._running = False
            cls._shutdown_event.set()
        if cls._watchdog_thread:
            cls._watchdog_thread.join(timeout=3.0)
            cls._watchdog_thread = None
            log.info("Lifecycle: Heartbeat watchdog stopped.")

    @classmethod
    def shutdown(cls) -> None:
        """
        Coordinates full ecosystem teardown: stops watchdogs, triggers async 
        task cancellations, and fires synchronous shutdown hooks.
        """
        log.warning("Lifecycle: Initiating graceful ecosystem shutdown sequence...")
        cls.stop_heartbeat_watchdog()

        # 1. Triggers structured async task cancellation
        loop = CentralLoopManager.get_loop()
        if loop and loop.is_running():
            log.info("Lifecycle: Cancelling enqueued async tasks via CentralLoopManager...")
            asyncio.run_coroutine_threadsafe(
                CentralLoopManager.cancel_all_tasks(),
                loop
            ).result(timeout=5.0)

        # 2. Fire synchronous shutdown callbacks
        with cls._lock:
            callbacks = list(cls._shutdown_callbacks)
            cls._shutdown_callbacks.clear()

        for cb in callbacks:
            try:
                log.debug(f"Lifecycle: Invoking shutdown hook: {cb}")
                cb()
            except Exception as e:
                log.error(f"Lifecycle: Shutdown hook failed: {e}")

        log.info("Lifecycle: Ecosystem teardown completed successfully.")

    @classmethod
    def _watchdog_loop(cls) -> None:
        """Watchdog loop verifying event loop latency and subsystem health."""
        while not cls._shutdown_event.is_set():
            # Check loop latency telemetries
            metrics = CentralLoopManager.get_health_metrics()
            latency = metrics.get("loop_latency_ms", 0.0)
            active_tasks = metrics.get("active_tasks_count", 0)

            if latency > 100.0:
                log.warning(f"Lifecycle Watchdog Warning: Asynchronous loop blockage! Latency is {latency}ms with {active_tasks} active tasks.")
            elif latency > 500.0:
                log.error(f"Lifecycle Watchdog CRITICAL: Severe event loop block detected ({latency}ms). Triggering auto-recovery...")
                try:
                    from core.self_healing import orchestrate_recovery
                    orchestrate_recovery()
                except Exception as e:
                    log.error(f"Lifecycle: Watchdog failed to invoke self-healing recovery: {e}")

            time.sleep(5.0)
