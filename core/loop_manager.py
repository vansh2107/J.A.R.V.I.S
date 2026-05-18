"""
core/loop_manager.py — Centralized Asyncio Event Loop Scheduler & Concurrency Guard
─────────────────────────────────────────────────────────────────────────────
Thread-safely orchestrates background tasks across J.A.R.V.I.S + VERONICA.
Implements execution task pools, automated backpressure caps, timeout protection,
event loop health metrics, and safe structured cancellation on system shutdown.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any, Coroutine, Dict, Optional, Set

log = logging.getLogger("jarvis.loop_manager")


class CentralLoopManager:
    """
    Central Task Scheduler and Event Loop Concurrency Guard.
    Manages thread-safe asynchronous task execution, task lifecycle registries,
    timeouts, backpressure limits, and structural cancellation.
    """

    _loop: Optional[asyncio.AbstractEventLoop] = None
    _active_tasks: Set[asyncio.Task[Any]] = set()
    _lock = threading.RLock()
    
    # Backpressure limit configuration
    MAX_CONCURRENT_TASKS = 200
    
    # Loop health monitoring variables
    _last_tick_time: float = time.time()
    _loop_latency: float = 0.0

    @classmethod
    def set_loop(cls, loop: asyncio.AbstractEventLoop) -> None:
        """Register the running event loop and launch loop health tracking."""
        with cls._lock:
            cls._loop = loop
            cls._last_tick_time = time.time()
            log.info("CentralLoopManager: Main event loop successfully registered.")
            
            # Schedule loop heartbeat ticker
            cls.run_coroutine(cls._health_heartbeat_loop())

    @classmethod
    def get_loop(cls) -> Optional[asyncio.AbstractEventLoop]:
        """Retrieve the central loop safely."""
        with cls._lock:
            if cls._loop is not None and cls._loop.is_running():
                return cls._loop
            try:
                return asyncio.get_running_loop()
            except RuntimeError:
                return None

    @classmethod
    def run_coroutine(cls, coro: Coroutine[Any, Any, Any], timeout: Optional[float] = None) -> Optional[Any]:
        """
        Safely schedule a coroutine with backpressure guards and timeout safety.
        Returns the Task handle (when inside async) or a thread-safe Future wrapper.
        """
        loop = cls.get_loop()
        if loop is None or not loop.is_running():
            log.warning("CentralLoopManager: Loop not active. Rejected coroutine scheduling.")
            return None

        # 1. Backpressure management check
        with cls._lock:
            # Clean up dead tasks from registry first
            cls._active_tasks = {t for t in cls._active_tasks if not t.done()}
            if len(cls._active_tasks) >= cls.MAX_CONCURRENT_TASKS:
                log.error(f"CentralLoopManager Backpressure: Task rejected! Peak load exceeded limit of {cls.MAX_CONCURRENT_TASKS} active tasks.")
                return None

        # Helper callback to clean up task registry upon completion
        def _task_done_callback(task: asyncio.Task[Any]) -> None:
            with cls._lock:
                cls._active_tasks.discard(task)
                try:
                    # Capture unhandled exceptions to prevent silent task death
                    if not task.cancelled() and task.exception() is not None:
                        log.error(f"CentralLoopManager: Unhandled task exception observed: {task.exception()}")
                except (asyncio.CancelledError, asyncio.InvalidStateError):
                    pass

        # 2. Wrap coroutine in a timeout constraint if requested
        async def _timeout_wrapper() -> Any:
            if timeout is not None:
                return await asyncio.wait_for(coro, timeout=timeout)
            return await coro

        # 3. Schedule coroutine securely based on caller thread context
        try:
            current_loop = asyncio.get_running_loop()
            if current_loop == loop:
                task = current_loop.create_task(_timeout_wrapper())
                with cls._lock:
                    cls._active_tasks.add(task)
                task.add_done_callback(_task_done_callback)
                return task
        except RuntimeError:
            pass

        # Scheduled from synchronous worker thread (e.g. speech worker, UI listener)
        future = asyncio.run_coroutine_threadsafe(_timeout_wrapper(), loop)
        
        # In threadpool calls, we wrap the completed future and associate the task
        def _future_done(f: Any) -> None:
            # Task registration cleanup occurs inside the internal async loop
            pass
        future.add_done_callback(_future_done)
        return future

    @classmethod
    async def cancel_all_tasks(cls) -> None:
        """Structured cancellation: cancel and clean up all enqueued tasks gracefully."""
        log.info("CentralLoopManager: Starting structured cancellation of active tasks...")
        with cls._lock:
            targets = list(cls._active_tasks)
            cls._active_tasks.clear()

        if not targets:
            return

        for task in targets:
            if not task.done():
                task.cancel()

        # Wait for all cancelled tasks to yield/finish
        await asyncio.gather(*targets, return_exceptions=True)
        log.info(f"CentralLoopManager: Cancelled and joined {len(targets)} background tasks.")

    @classmethod
    def get_health_metrics(cls) -> Dict[str, Any]:
        """Return central event loop execution health telemetries."""
        with cls._lock:
            return {
                "active_tasks_count": len(cls._active_tasks),
                "max_allowed_tasks": cls.MAX_CONCURRENT_TASKS,
                "loop_latency_ms": round(cls._loop_latency * 1000, 2),
                "loop_healthy": cls._loop_latency < 0.100,  # Warning if latency > 100ms
            }

    @classmethod
    async def _health_heartbeat_loop(cls) -> None:
        """Periodic background ticker evaluating event-loop scheduling latency."""
        while True:
            try:
                t0 = time.time()
                await asyncio.sleep(2.0)  # Sleep yields loop control
                t1 = time.time()
                
                # Under heavy blockages, actual elapsed time exceeds sleeping target
                elapsed = t1 - t0
                with cls._lock:
                    cls._loop_latency = max(0.0, elapsed - 2.0)
                    if cls._loop_latency > 0.050:
                        log.warning(f"CentralLoopManager Health: Event loop blockage detected. Thread latency: {round(cls._loop_latency * 1000, 2)}ms")
            except asyncio.CancelledError:
                break
            except Exception as e:
                log.debug(f"CentralLoopManager: Health heartbeat ticker error: {e}")
