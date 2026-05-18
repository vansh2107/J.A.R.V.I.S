"""
Memory Retrieval and Contextual Recall Engine for VERONICA.
Evaluates query keywords, fades aged nodes, and performs link graph traversals.
"""

from __future__ import annotations
import time
from typing import Any, Dict, List, Tuple, Optional
from veronica.interfaces import IDatabase
from veronica.di import container
from veronica.memory.interfaces import IMemoryRetrievalEngine, IMemoryDecayManager
from veronica.memory.models import UnifiedMemoryNode
from veronica.memory.decay import VeronicaMemoryDecayManager


class VeronicaMemoryRetrievalEngine(IMemoryRetrievalEngine):
    """Retrieves contextually relevant memory nodes while applying fading curves and limits."""

    def __init__(self) -> None:
        self._db: Optional[IDatabase] = None
        self._decay: IMemoryDecayManager = VeronicaMemoryDecayManager()

    async def retrieve_contextual_memories(
        self,
        query: str,
        active_context: Dict[str, Any],
        limit: int = 4
    ) -> List[Dict[str, Any]]:
        """
        Search memories matching query context, temporal hour offsets, and dynamic fade curves.
        Limits quantity of recall to avoid creepy over-detailed summaries.
        """
        if not self._db:
            self._db = container.resolve(IDatabase)

        # 1. Fetch recent memories from database
        sql = """
        SELECT id, created_at, updated_at, category, summary, details, importance, access_count, last_accessed_at
        FROM veronica_memories
        ORDER BY last_accessed_at DESC
        LIMIT 100
        """
        rows = await self._db.fetch_all(sql)
        nodes = [UnifiedMemoryNode.from_db_row(r) for r in rows]

        # 2. Score and rank memories contextually
        scored_nodes: List[Tuple[float, UnifiedMemoryNode]] = []
        q_words = [w.lower().strip() for w in query.split() if len(w) > 2]
        current_hour = active_context.get("hour_of_day", time.localtime().tm_hour)

        for node in nodes:
            # Apply forgetting curve decay to importance score
            decayed_imp = self._decay.calculate_decayed_importance(
                node.importance,
                node.updated_at,
                node.access_count
            )

            # Prevent creepy recall of highly faded minor details
            if self._decay.is_forgotten(decayed_imp, threshold=0.18):
                continue

            # Base relevance is the decayed importance
            relevance = decayed_imp

            # A. Lexical search matches on summary/details
            combined_text = (node.summary + " " + str(node.details)).lower()
            match_count = sum(1 for qw in q_words if qw in combined_text)
            if q_words:
                relevance += (match_count / len(q_words)) * 0.4

            # B. Temporal/Routine matches (e.g. routine matched to current time window)
            temporal = node.details.get("temporal_metadata", {})
            if temporal:
                node_hour = temporal.get("hour_of_day")
                if node_hour is not None and abs(node_hour - current_hour) <= 2:
                    relevance += 0.15  # Temporal alignment boost!

            scored_nodes.append((relevance, node))

        # Rank in descending order of relevance
        scored_nodes.sort(key=lambda x: x[0], reverse=True)

        # 3. Format result nodes, update retrieval metrics in database asynchronously
        recalled_list: List[Dict[str, Any]] = []
        nodes_to_update: List[UnifiedMemoryNode] = []

        for score, node in scored_nodes[:limit]:
            node.access_count += 1
            node.last_accessed_at = time.time()
            nodes_to_update.append(node)

            recalled_list.append({
                "id": node.id,
                "memory_type": node.memory_type,
                "summary": node.summary,
                "relevance_score": round(score, 2),
                "decayed_importance": round(node.importance, 2),
                "details": node.details
            })

        # Update access metrics in DB (non-blocking thread transaction)
        if nodes_to_update:
            asyncio.create_task(self._update_access_stats(nodes_to_update))

        return recalled_list

    async def find_semantic_links(self, memory_id: str) -> List[Tuple[str, str, float]]:
        """Traverse relationship paths connected to a specific memory ID."""
        if not self._db:
            self._db = container.resolve(IDatabase)

        sql = """
        SELECT details
        FROM veronica_memories
        WHERE id = :id
        """
        row = await self._db.fetch_one(sql, {"id": memory_id})
        if not row:
            return []

        node = UnifiedMemoryNode.from_db_row({"id": memory_id, "created_at": 0, "updated_at": 0, "summary": "", "details": row["details"]})
        return [(l.target_id, l.relation_type, l.strength) for l in node.semantic_links]

    async def _update_access_stats(self, nodes: List[UnifiedMemoryNode]) -> None:
        """Update last accessed metrics and increment access counters in the database."""
        if not self._db:
            return
        
        queries = []
        params = {}
        for i, node in enumerate(nodes):
            q = f"""
            UPDATE veronica_memories
            SET access_count = :ac_{i}, last_accessed_at = :la_{i}
            WHERE id = :id_{i}
            """
            queries.append(q)
            params[f"ac_{i}"] = node.access_count
            params[f"la_{i}"] = node.last_accessed_at
            params[f"id_{i}"] = node.id

        try:
            await self._db.execute(";\n".join(queries), params)
        except Exception:
            pass
import asyncio
