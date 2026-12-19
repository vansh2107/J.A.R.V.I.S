"""
Central Coordinating Orchestrator for the VERONICA Autonomous Cognitive Subsystem.
Wires up the Dependency Injection container, orchestrates engine boots via the Lifecycle Manager,
subscribes to J.A.R.V.I.S events, and drives the cognitive reasoning and proactive suggestion pipeline.
"""

from __future__ import annotations
import asyncio
import time
from typing import Any, Dict, Optional
from veronica.interfaces import ILifecycle, IEventBus, IDatabase, ICognitiveEngine, IBehavioralEngine, IInitiativeEngine, IMemoryEngine
from veronica.di import container
from veronica.logging import VeronicaLogger
from veronica.config import VeronicaConfig
from veronica.lifecycle import VeronicaLifecycleManager


class VeronicaOrchestrator(ILifecycle):
    """The central coordinating brain of VERONICA, linking the event bus, cognition, behavior, and memory."""

    def __init__(self, db_url: Optional[str] = None) -> None:
        self.db_url = db_url or VeronicaConfig.DB_URL
        self._lifecycle: Optional[VeronicaLifecycleManager] = None
        self._event_bus: Optional[IEventBus] = None
        self._cognition: Optional[ICognitiveEngine] = None
        self._behavior: Optional[IBehavioralEngine] = None
        self._initiative: Optional[IInitiativeEngine] = None
        self._memory: Optional[IMemoryEngine] = None
        self._running = False
        self._lock = asyncio.Lock()
        self._initiative_loop_task: Optional[asyncio.Task] = None

    async def initialize(self) -> None:
        """Initialize, register services in DI container, register in Lifecycle, and boot all engines."""
        async with self._lock:
            if self._running:
                return

            VeronicaLogger.info("Starting VERONICA Orchestrator initialization...")

            # 1. Instantiate the modular components
            from veronica.db import VeronicaDatabase
            from veronica.event_bus import VeronicaEventBusBridge
            from veronica.memory.engine import VeronicaMemoryEngine
            from veronica.cognition.engine import VeronicaCognitiveEngine
            from veronica.behavior.engine import VeronicaBehavioralEngine
            from veronica.initiative.engine import VeronicaInitiativeEngine
            from veronica.observation.pipeline import VeronicaObservationPipeline
            from veronica.observation.interfaces import IObservationPipeline
            from veronica.cognition.kernel import CognitiveKernel
            from veronica.integration import integration_coordinator

            db = VeronicaDatabase(self.db_url)
            event_bus = VeronicaEventBusBridge()
            memory = VeronicaMemoryEngine()
            cognition = VeronicaCognitiveEngine()
            behavior = VeronicaBehavioralEngine()
            initiative = VeronicaInitiativeEngine()
            pipeline = VeronicaObservationPipeline()
            kernel = CognitiveKernel()

            # 2. Register all components into the thread-safe DI container
            container.register_singleton(IDatabase, db)
            container.register_singleton(IEventBus, event_bus)
            container.register_singleton(IMemoryEngine, memory)
            container.register_singleton(ICognitiveEngine, cognition)
            container.register_singleton(IBehavioralEngine, behavior)
            container.register_singleton(IInitiativeEngine, initiative)
            container.register_singleton(IObservationPipeline, pipeline)
            container.register_singleton(CognitiveKernel, kernel)

            # 3. Setup Lifecycle Manager and register boot order
            self._lifecycle = VeronicaLifecycleManager()
            container.register_singleton(VeronicaLifecycleManager, self._lifecycle)

            self._lifecycle.register_service(db)
            self._lifecycle.register_service(event_bus)
            self._lifecycle.register_service(pipeline)  # Boot pipeline after db/event_bus
            self._lifecycle.register_service(memory)
            self._lifecycle.register_service(behavior)
            self._lifecycle.register_service(cognition)
            self._lifecycle.register_service(initiative)
            self._lifecycle.register_service(kernel)
            self._lifecycle.register_service(integration_coordinator) # Bridge synchronization

            # 4. Trigger the bootstrap of all dependencies
            await self._lifecycle.initialize()

            # 5. Connect instance variables to verified DI handles
            self._event_bus = event_bus
            self._cognition = cognition
            self._behavior = behavior
            self._initiative = initiative
            self._memory = memory
            self._pipeline = pipeline
            self._kernel = kernel
            
            # Start queue listener on EventBus Bridge
            await event_bus.start()

            # 6. Subscribe to ecosystem topics
            # Listening to wildcard '*' captures user active status, idle, screen context, apps, etc.
            self._event_bus.subscribe("*", self._on_ecosystem_event)
            self._event_bus.subscribe("veronica_feedback_received", self._on_initiative_feedback)

            # 7. Start periodic initiative check background loop
            self._running = True
            self._initiative_loop_task = asyncio.create_task(self._background_initiative_loop())
            self._lifecycle.track_background_task(self._initiative_loop_task)

            VeronicaLogger.info("VERONICA Orchestrator is online and operational.")

    async def shutdown(self) -> None:
        """Teardown orchestrator loops, event handlers, and invoke lifecycle shutdown of components."""
        async with self._lock:
            if not self._running:
                return

            VeronicaLogger.info("Shutting down VERONICA Orchestrator...")
            self._running = False

            # Stop initiative task
            if self._initiative_loop_task is not None:
                self._initiative_loop_task.cancel()
                try:
                    await self._initiative_loop_task
                except asyncio.CancelledError:
                    pass
                self._initiative_loop_task = None

            # Stop Event Bus Bridge
            if self._event_bus is not None:
                self._event_bus.unsubscribe("*", self._on_ecosystem_event)
                self._event_bus.unsubscribe("veronica_feedback_received", self._on_initiative_feedback)
                # Cast to concrete to stop bridge callbacks
                if hasattr(self._event_bus, "stop"):
                    await self._event_bus.stop()

            # Shutdown components via Lifecycle Manager
            if self._lifecycle is not None:
                await self._lifecycle.shutdown()
                self._lifecycle = None

            self._event_bus = None
            self._cognition = None
            self._behavior = None
            self._initiative = None
            self._memory = None
            self._pipeline = None

            VeronicaLogger.info("VERONICA Orchestrator shutdown complete.")

    async def _on_ecosystem_event(self, event: Dict[str, Any]) -> None:
        """Unified gateway for incoming events. Evaluates cognition and initiative pipeline."""
        topic = event.get("event_type", "")
        payload = event.get("payload", {})
        subsystem = event.get("subsystem", "")

        # Skip events fired by veronica herself
        if subsystem == "veronica":
            return

        VeronicaLogger.debug(f"Orchestrator received event: '{topic}' from subsystem '{subsystem}'")

        try:
            # 1. Log observation in high-throughput pipeline queue (handles deduplication, scoring & batching!)
            await self._pipeline.ingest(
                source=subsystem or "unknown",
                category=topic,
                raw_payload=payload
            )

            # 2. Formulate internal thought
            thought_data = await self._cognition.formulate_thought(trigger_event=event)

            # 3. If the thought includes a direct candidate initiative action, process it
            action = thought_data.get("action")
            if action:
                # Add action to context payload for evaluation
                context = {
                    "event_type": topic,
                    "payload": payload,
                    "cognitive_action": action
                }
                await self._initiative.evaluate_initiative(context)

        except Exception as e:
            VeronicaLogger.error(f"Error executing cognitive pipeline on event '{topic}': {e}")

    async def _on_initiative_feedback(self, event: Dict[str, Any]) -> None:
        """Triggered when the user responds (accepts or rejects) to a proactive suggestion."""
        payload = event.get("payload", {})
        initiative_id = payload.get("initiative_id")
        feedback = payload.get("feedback")  # 'accepted', 'ignored', 'rejected'

        if initiative_id and feedback:
            try:
                await self._initiative.record_initiative_feedback(initiative_id, feedback)
            except Exception as e:
                VeronicaLogger.error(f"Failed to record initiative feedback: {e}")

    async def _background_initiative_loop(self) -> None:
        """Periodic background worker checking general context properties for autonomous suggestions."""
        # Warmup delay
        await asyncio.sleep(20)

        while self._running:
            try:
                # Synthesize standard context packet for rule-based check
                context = {
                    "event_type": "periodic_check",
                    "timestamp": time.time(),
                    "payload": {}
                }
                
                # Check for suggestions
                await self._initiative.evaluate_initiative(context)

            except asyncio.CancelledError:
                break
            except Exception as e:
                VeronicaLogger.error(f"Error in background initiative evaluation loop: {e}")

            # Sleep interval
            await asyncio.sleep(VeronicaConfig.INITIATIVE_EVAL_INTERVAL_SEC)


# Global orchestrator singleton instance accessor
orchestrator = VeronicaOrchestrator()
