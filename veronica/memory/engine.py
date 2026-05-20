"""
Memory Management and Consolidation Engine for VERONICA.
Orchestrates long-term consolidation, habit clustering, contradiction detection, and node updates.
"""

from __future__ import annotations
import asyncio
import json
import time
from typing import Any, Dict, List, Optional
from veronica.interfaces import IMemoryEngine, IDatabase
from veronica.di import container
from veronica.logging import VeronicaLogger
from veronica.memory.interfaces import IMemoryManager, IMemoryRetrievalEngine
from veronica.memory.models import (
    UnifiedMemoryNode,
    EpisodicMemoryNode,
    SemanticMemoryNode,
    BehavioralMemoryNode,
    EmotionalMemoryNode,
    MemoryRelation
)
from veronica.memory.decay import VeronicaMemoryDecayManager
from veronica.memory.retrieval import VeronicaMemoryRetrievalEngine
from veronica.config import VeronicaConfig


class VeronicaMemoryEngine(IMemoryEngine, IMemoryManager):
    """Central manager handling memory consolidation, storage writes, and recall operations."""

    def __init__(self) -> None:
        self._db: Optional[IDatabase] = None
        self._decay = VeronicaMemoryDecayManager()
        self._retrieval = VeronicaMemoryRetrievalEngine()
        self._running = False
        self._lock = asyncio.Lock()
        self._consolidation_task: Optional[asyncio.Task] = None

    async def initialize(self) -> None:
        """Acquire database handler, launch background consolidation loops."""
        async with self._lock:
            if self._running:
                return

            self._db = container.resolve(IDatabase)
            self._running = True
            
            # Start periodic background consolidation loop
            self._consolidation_task = asyncio.create_task(self._background_consolidation_loop())

            # Register task with Lifecycle if available
            try:
                from veronica.lifecycle import VeronicaLifecycleManager
                lifecycle = container.resolve(VeronicaLifecycleManager)
                lifecycle.track_background_task(self._consolidation_task)
            except Exception:
                pass

            VeronicaLogger.debug("Memory consolidation engine online.")

    async def shutdown(self) -> None:
        """Gracefully cancel and wrap up background task cycles."""
        async with self._lock:
            if not self._running:
                return

            self._running = False
            if self._consolidation_task is not None:
                self._consolidation_task.cancel()
                try:
                    await self._consolidation_task
                except asyncio.CancelledError:
                    pass
                self._consolidation_task = None

            self._db = None
            VeronicaLogger.debug("Memory consolidation engine shut down.")

    # --- Public IMemoryEngine Methods ---
    async def get_memory_summary(self) -> str:
        """Retrieve a direct narrative summary of consolidated semantic rules and active habits."""
        if not self._db:
            return "Cognitive companion initialized. Memory summary empty."

        sql = """
        SELECT summary
        FROM veronica_memories
        WHERE category = 'semantic'
        ORDER BY importance DESC, last_accessed_at DESC
        LIMIT 6
        """
        try:
            rows = await self._db.fetch_all(sql)
            if not rows:
                return "All cognitive systems nominal. Learning active."
            
            summaries = [r["summary"] for r in rows]
            return "Consolidated Context: " + " | ".join(summaries)
        except Exception as e:
            return f"Memory indices active. [{e}]"

    async def add_long_term_memory(self, category: str, summary: str, details: Optional[str] = None, importance: float = 0.5) -> str:
        """Write a consolidated long-term memory node directly."""
        try:
            details_payload = json.loads(details) if details else {}
        except json.JSONDecodeError:
            details_payload = {"raw_details": details} if details else {}

        node = UnifiedMemoryNode(
            memory_type=category,
            summary=summary,
            details=details_payload,
            importance=importance
        )
        await self._write_memory_node(node)
        return node.id

    async def query_relevant_memories(self, context_query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Query memory database for long-term items relevant to the contextual query."""
        return await self.retrieve_relevant_context(context_query, {}, limit)

    async def consolidate_observations(self) -> int:
        """Background worker function: consolidate short-term observations into long-term memories."""
        return await self.trigger_consolidation_cycle()

    # --- IMemoryManager concrete methods ---
    async def record_episodic_memory(self, event_summary: str, details: str, emotional_tone: str, importance: float) -> str:
        """Store a structured Episodic event node."""
        node = UnifiedMemoryNode(
            memory_type="episodic",
            summary=event_summary,
            details={
                "dialogue": details,
                "emotional_tone": emotional_tone,
                "event_time": time.time()
            },
            importance=importance
        )
        await self._write_memory_node(node)
        return node.id

    async def record_semantic_fact(self, key: str, value: str, confidence: float) -> str:
        """
        Record a generalized semantic conceptual node.
        Includes automatic Contradiction Detection before inserting.
        """
        summary = f"User preference learned: {key} is {value}"
        
        # Contradiction Detection: inspect if any existing fact contradicts this key
        contradicting_node_id = await self._detect_contradiction(key, value)
        
        node = UnifiedMemoryNode(
            memory_type="semantic",
            summary=summary,
            details={
                "fact_key": key,
                "fact_value": value,
                "confidence": confidence
            },
            importance=0.60
        )

        if contradicting_node_id:
            # Wire up contradicts relationship link
            relation = MemoryRelation(
                target_id=contradicting_node_id,
                relation_type="contradicts",
                strength=0.9
            )
            node.semantic_links.append(relation)
            VeronicaLogger.info(f"Contradiction detected! Linked memory {node.id} -> contradicts -> {contradicting_node_id}")

        await self._write_memory_node(node)
        return node.id

    async def retrieve_relevant_context(self, query: str, active_context: Dict[str, Any], limit: int = 4) -> List[Dict[str, Any]]:
        """Proxy query directly to retrieval search rankings."""
        return await self._retrieval.retrieve_contextual_memories(query, active_context, limit)

    async def trigger_consolidation_cycle(self) -> int:
        """
        Absorb recent unconsolidated observations, group them, update routines,
        apply reinforcement, and purge redundant raw data.
        """
        if not self._db:
            return 0

        VeronicaLogger.debug("Consolidation cycle: Analyzing recent observations...")

        # 1. Fetch unconsolidated records
        sql = """
        SELECT id, timestamp, observation_type, payload, importance, consolidated
        FROM veronica_observations
        WHERE consolidated = 0
        ORDER BY timestamp ASC
        LIMIT 50
        """
        rows = await self._db.fetch_all(sql)
        if not rows:
            return 0

        # Group observations by category
        from veronica.observation.models import CognitiveObservation
        obs_list = [CognitiveObservation.from_db_row(r) for r in rows]
        
        categories: Dict[str, List[CognitiveObservation]] = {}
        for obs in obs_list:
            categories.setdefault(obs.category, []).append(obs)

        consolidated_count = 0

        # 2. Group & Synthesize routines and reinforce existing facts
        for cat, list_obs in categories.items():
            if cat == "coding_streak":
                # Consolidate programming sessions into a developer habit node
                total_mins = sum(o.context.get("minutes", 0) for o in list_obs)
                avg_mins = total_mins / len(list_obs)
                
                # Check if we already have a long-term development habit node
                existing_sql = """
                SELECT id, details, importance, access_count
                FROM veronica_memories
                WHERE category = 'semantic' AND summary LIKE '%frequent coding%'
                """
                existing_row = await self._db.fetch_one(existing_sql)
                
                if existing_row:
                    # Reinforce the existing memory (extends its decay life!)
                    node = UnifiedMemoryNode.from_db_row(existing_row)
                    node.importance = min(1.0, node.importance + 0.05)
                    node.updated_at = time.time()
                    node.access_count += 1
                    node.summary = f"User conducts frequent coding streaks (synthesized duration: {int(avg_mins)}m)"
                    await self._write_memory_node(node)
                else:
                    # Create new habit node
                    node = UnifiedMemoryNode(
                        memory_type="semantic",
                        summary=f"User conducts frequent coding streaks (synthesized duration: {int(avg_mins)}m)",
                        details={"habit_type": "coding", "avg_duration_min": avg_mins},
                        importance=0.65
                    )
                    await self._write_memory_node(node)
                
                consolidated_count += len(list_obs)

            elif cat in ["battery_low", "battery_critical", "error_occurred", "system_failure"]:
                # Consolidate severe errors as long-term emotional/system warning indices
                for o in list_obs:
                    err_msg = o.context.get("error", "General Failure")
                    node = UnifiedMemoryNode(
                        memory_type="emotional",
                        summary=f"System stress logged: {err_msg[:60]}",
                        details={"error_message": err_msg, "source": o.source, "average_stress": o.emotional_weight},
                        importance=o.importance_score
                    )
                    await self._write_memory_node(node)
                consolidated_count += len(list_obs)

            else:
                # General default consolidation
                consolidated_count += len(list_obs)

        # 3. Mark raw processed observations as consolidated = 1 in database
        ids = [f"'{o.id}'" for o in obs_list]
        if ids:
            update_sql = f"UPDATE veronica_observations SET consolidated = 1 WHERE id IN ({','.join(ids)})"
            await self._db.execute(update_sql)

        # 4. Natural Forgetting: Clean up/prune highly decayed transient raw data to prevent bloat
        # Remove observations older than 7 days that are consolidated
        week_ago = time.time() - (7 * 86400)
        cleanup_sql = "DELETE FROM veronica_observations WHERE consolidated = 1 AND timestamp < :limit"
        await self._db.execute(cleanup_sql, {"limit": week_ago})

        VeronicaLogger.debug(f"Consolidation cycle completed. Consolidated {consolidated_count} observations.")
        return consolidated_count

    # --- Internal Storage Writers ---
    async def _write_memory_node(self, node: UnifiedMemoryNode) -> None:
        """Insert or replace a UnifiedMemoryNode into the SQLite storage layer."""
        if not self._db:
            return
        
        row = node.to_db_row()
        sql = """
        INSERT OR REPLACE INTO veronica_memories (id, created_at, updated_at, category, summary, details, importance, access_count, last_accessed_at)
        VALUES (:id, :created_at, :updated_at, :category, :summary, :details, :importance, :access_count, :last_accessed_at)
        """
        await self._db.execute(sql, row)

    async def _detect_contradiction(self, key: str, value: str) -> Optional[str]:
        """Inspect if any registered semantic node contradicts the incoming key-value."""
        if not self._db:
            return None

        # Look up similar semantic records matching this fact key
        sql = """
        SELECT id, details
        FROM veronica_memories
        WHERE category = 'semantic'
        """
        rows = await self._db.fetch_all(sql)
        for r in rows:
            node = UnifiedMemoryNode.from_db_row({"id": r["id"], "created_at": 0, "updated_at": 0, "summary": "", "details": r["details"]})
            fact_key = node.details.get("fact_key")
            fact_val = node.details.get("fact_value")

            if fact_key == key and fact_val != value:
                # Contradiction found! Decrease confidence of old node to trigger decay fading!
                node.details["confidence"] = max(0.10, node.details.get("confidence", 1.0) - 0.50)
                node.importance = max(0.15, node.importance - 0.30)
                node.updated_at = time.time()  # Forces recalculation of forgetting curve
                await self._write_memory_node(node)
                
                return node.id

        return None

    # --- Background Loop Task ---
    async def _background_consolidation_loop(self) -> None:
        """Periodic background consolidation cycle."""
        # Initial sleep warmup
        await asyncio.sleep(30)

        while self._running:
            try:
                await self.trigger_consolidation_cycle()
            except asyncio.CancelledError:
                break
            except Exception as e:
                VeronicaLogger.error(f"Error inside background memory consolidation loop: {e}")

            # Consolidate observations every 120 seconds
            await asyncio.sleep(VeronicaConfig.MEMORY_CONSOLIDATION_INTERVAL_SEC)
