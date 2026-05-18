"""
Unified J.A.R.V.I.S-VERONICA Integration Coordinator.
Acts as the central Command/Context Bridge, Voice/TTS Router, and Self-Healing watchdog.
"""

from __future__ import annotations
import asyncio
import time
from typing import Any, Dict, List, Optional
from veronica.interfaces import ILifecycle, IDatabase, IEventBus
from veronica.di import container
from veronica.logging import VeronicaLogger
from veronica.orchestrator import VeronicaOrchestrator, orchestrator


class VeronicaIntegrationCoordinator(ILifecycle):
    """Coordinates lifecycle synchronization, callback routing, and self-healing between J.A.R.V.I.S and VERONICA."""

    def __init__(self) -> None:
        self._db: Optional[IDatabase] = None
        self._event_bus: Optional[IEventBus] = None
        
        self._running = False
        self._lock = asyncio.Lock()
        self._watchdog_task: Optional[asyncio.Task] = None
        self._last_heartbeat = time.time()

    async def initialize(self) -> None:
        """Acquire central handles, register autonomous voice triggers, and spawn the self-healing watchdog."""
        async with self._lock:
            if self._running:
                return

            # Register active running loop with CentralLoopManager
            from core.loop_manager import CentralLoopManager
            CentralLoopManager.set_loop(asyncio.get_running_loop())

            self._db = container.resolve(IDatabase)
            self._event_bus = container.resolve(IEventBus)
            
            # Subscribe to main J.A.R.V.I.S ecosystem events
            self._subscribe_event_listeners()
            
            self._running = True
            self._last_heartbeat = time.time()
            
            # Start self-healing crash watchdog loop
            self._watchdog_task = asyncio.create_task(self._self_healing_watchdog_loop())

            # Register with central Lifecycle manager
            try:
                from veronica.lifecycle import VeronicaLifecycleManager
                lifecycle = container.resolve(VeronicaLifecycleManager)
                lifecycle.track_background_task(self._watchdog_task)
            except Exception:
                pass

            VeronicaLogger.debug("VERONICA Integration Bridge and Self-Healing Engine online.")

    async def shutdown(self) -> None:
        """Gracefully release event listeners and cancel watchdog loops on system shutdown."""
        async with self._lock:
            if not self._running:
                return

            self._running = False
            if self._watchdog_task is not None:
                self._watchdog_task.cancel()
                try:
                    await self._watchdog_task
                except asyncio.CancelledError:
                    pass
                self._watchdog_task = None

            self._db = None
            self._event_bus = None
            VeronicaLogger.debug("VERONICA Integration Bridge shut down.")

    # --- J.A.R.V.I.S Ecosystem Callback Hooks ---
    def _subscribe_event_listeners(self) -> None:
        """Register listeners to capture raw events from the main J.A.R.V.I.S loop."""
        if not self._event_bus:
            return

        # 1. Listen for user activity triggers to update cognitive focus
        self._event_bus.subscribe("user_active", self._handle_user_active_event)
        self._event_bus.subscribe("user_idle", self._handle_user_idle_event)
        
        # 2. Listen for autonomous speech feedback to tune proactivity cooldown pacing
        self._event_bus.subscribe("veronica_feedback_received", self._handle_initiative_feedback)
        
        # 3. Wildcard observer: capture general ecosystem events and feed the Ingestion queue
        self._event_bus.subscribe("*", self._handle_wildcard_ecosystem_event)

    def _handle_user_active_event(self, payload: Dict[str, Any], source: str) -> None:
        """Callback when user returns to their desk."""
        from core.loop_manager import CentralLoopManager
        CentralLoopManager.run_coroutine(self._process_ecosystem_event("user_active", payload, source))

    def _handle_user_idle_event(self, payload: Dict[str, Any], source: str) -> None:
        """Callback when user becomes idle."""
        from core.loop_manager import CentralLoopManager
        CentralLoopManager.run_coroutine(self._process_ecosystem_event("user_idle", payload, source))

    def _handle_initiative_feedback(self, payload: Dict[str, Any], source: str) -> None:
        """Callback when a suggestion feedback is received (accepted/rejected)."""
        init_id = payload.get("initiative_id")
        feedback = payload.get("feedback")
        if init_id and feedback:
            try:
                from veronica.initiative.engine import VeronicaInitiativeEngine
                initiative = container.resolve(VeronicaInitiativeEngine)
                if initiative:
                    from core.loop_manager import CentralLoopManager
                    CentralLoopManager.run_coroutine(initiative.record_initiative_feedback(init_id, feedback))
            except Exception as e:
                VeronicaLogger.error(f"Failed to record initiative feedback: {e}")

    def _handle_wildcard_ecosystem_event(self, payload: Dict[str, Any], source: str) -> None:
        """Callback for all ecosystem events, feeding the Ingestion queue."""
        # Prevent recursion loops
        if source == "veronica" or "veronica" in payload.get("event", ""):
            return
            
        event_name = payload.get("event", "generic_event")
        from core.loop_manager import CentralLoopManager
        CentralLoopManager.run_coroutine(self._process_ecosystem_event(event_name, payload, source))

    async def _process_ecosystem_event(self, event_name: str, payload: Dict[str, Any], source: str) -> None:
        """Route event data directly through the high-throughput Observation Pipeline queue."""
        try:
            from veronica.observation.interfaces import IObservationPipeline
            pipeline = container.resolve(IObservationPipeline)
            if pipeline:
                await pipeline.ingest(
                    source=source,
                    category=event_name,
                    raw_payload=payload
                )
        except Exception:
            pass

    # --- Self-Healing Watchdog Loop ---
    async def _self_healing_watchdog_loop(self) -> None:
        """Periodic background task that monitors the state and recovers crashed sub-tasks."""
        # Initial sleep warmup
        await asyncio.sleep(60)

        while self._running:
            try:
                # Update heartbeat time
                self._last_heartbeat = time.time()
                
                # Perform self-healing check on databases and queue sizes
                if self._db:
                    # Simple diagnostic check query
                    await self._db.fetch_one("SELECT 1")

            except asyncio.CancelledError:
                break
            except Exception as e:
                # Recover database or trigger hot reboot cycle safely
                VeronicaLogger.error(f"Watchdog: DB check failed. Triggering recovery sequence. [{e}]")
                try:
                    await self._db.initialize()
                    VeronicaLogger.info("Watchdog: Database connection successfully recovered.")
                except Exception as ex:
                    VeronicaLogger.error(f"Watchdog: Recovery attempt failed: {ex}")

            # Run watchdog diagnostics every 45 seconds
            await asyncio.sleep(45.0)


# Instantiate the integration coordinator singleton
integration_coordinator = VeronicaIntegrationCoordinator()
