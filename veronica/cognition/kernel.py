"""
veronica/cognition/kernel.py — J.A.R.V.I.S + VERONICA Central Cognitive Kernel
─────────────────────────────────────────────────────────────────────────────
Acts as the central cognitive kernel and unified authority. Coordinates global state,
context snapshots, thought pipelines, behavioral inferences, initiative generation,
and long-term memory retrieval/storage across the ecosystem.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional
from veronica.interfaces import (
    ILifecycle,
    IDatabase,
    IEventBus,
    ICognitiveEngine,
    IBehavioralEngine,
    IInitiativeEngine,
    IMemoryEngine
)
from veronica.di import container

log = logging.getLogger("veronica.cognition.kernel")


class CognitiveKernel(ILifecycle):
    """
    Central Cognitive Kernel.
    Routes all cognition, memories, observations, and proactive context operations
    through a single coordinate interface, enforcing architecture authority.
    """

    def __init__(self) -> None:
        self._db: Optional[IDatabase] = None
        self._event_bus: Optional[IEventBus] = None
        self._cognition: Optional[ICognitiveEngine] = None
        self._behavior: Optional[IBehavioralEngine] = None
        self._initiative: Optional[IInitiativeEngine] = None
        self._memory: Optional[IMemoryEngine] = None
        
        self._context: Dict[str, Any] = {}
        self._state: Dict[str, Any] = {"status": "initializing", "uptime_ticks": 0}
        self._running = False
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Acquire DI interfaces and boot coordinate state pools."""
        async with self._lock:
            if self._running:
                return

            log.info("CognitiveKernel: Initializing unified cognition authority...")
            self._db = container.resolve(IDatabase)
            self._event_bus = container.resolve(IEventBus)
            self._cognition = container.resolve(ICognitiveEngine)
            self._behavior = container.resolve(IBehavioralEngine)
            self._initiative = container.resolve(IInitiativeEngine)
            self._memory = container.resolve(IMemoryEngine)

            self._context = {
                "active_app": "General",
                "focus_level": 1.0,
                "stress_index": 0.05,
                "dialogue_state": "idle",
                "last_interaction": 0.0
            }
            self._state["status"] = "online"
            self._running = True
            log.info("CognitiveKernel: Central authority online and operational.")

    async def shutdown(self) -> None:
        """Shut down state monitoring pools."""
        async with self._lock:
            if not self._running:
                return

            self._running = False
            self._state["status"] = "offline"
            log.info("CognitiveKernel: Central authority shut down gracefully.")

    # ── Global Context & State Authority ──────────────────────────────────────
    def get_context(self) -> Dict[str, Any]:
        """Access consolidated state context snapshot."""
        return self._context.copy()

    def update_context(self, updates: Dict[str, Any]) -> None:
        """Atomically merge state updates and publish change events to Event Bus."""
        self._context.update(updates)
        if self._event_bus:
            self._event_bus.publish("context_changed", {"active_context": self._context.copy()})

    def get_global_state(self) -> Dict[str, Any]:
        """Get centralized status variables of the central brain."""
        return self._state.copy()

    # ── Shared Ingestion and Thought Pipelines ───────────────────────────────
    async def process_observation(self, obs_type: str, payload: Dict[str, Any], importance: float = 0.5) -> str:
        """Gateway for environmental context updates. Routes directly to memory buffers."""
        if not self._cognition:
            return ""
        return await self._cognition.register_observation(obs_type, payload, importance)

    async def generate_thought(self, trigger_event: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Execute active thinking cycle over consolidated short-term memories."""
        if not self._cognition:
            return {}
        return await self._cognition.formulate_thought(trigger_event)

    # ── Initiative Coordination ────────────────────────────────────────────────
    async def evaluate_initiative(self) -> Optional[Dict[str, Any]]:
        """Run cognitive check to determine if an autonomous suggestion should trigger."""
        if not self._initiative:
            return None
        return await self._initiative.evaluate_initiative(self._context)

    # ── Unified Memory Routing Layer ──────────────────────────────────────────
    async def recall_relevant_memories(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Search facts, episodic dialogues, and behavioral rhythms via one call."""
        if not self._memory:
            return []
        return await self._memory.query_relevant_memories(query, limit)

    async def record_episodic_event(self, summary: str, details: str, emotional_tone: str, importance: float) -> str:
        """Record an dialogue or OS workflow milestone."""
        if not self._memory:
            return ""
        # Route to concrete memory manager
        try:
            from veronica.memory.interfaces import IMemoryManager
            mgr = container.resolve(IMemoryManager)
            return await mgr.record_episodic_memory(summary, details, emotional_tone, importance)
        except Exception as e:
            log.error(f"CognitiveKernel: Memory route failed: {e}")
            return await self._memory.add_long_term_memory("episodic", summary, details, importance)
