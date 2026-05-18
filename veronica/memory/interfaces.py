"""
Interface protocols for VERONICA's Human-like Memory Architecture.
Defines storage, retrieval, decay, and consolidation contracts.
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional, Protocol, Tuple


class IMemoryNode(Protocol):
    """Standardized abstract protocol representing any node in VERONICA's memory network."""
    
    @property
    def node_id(self) -> str:
        """Unique memory node identifier."""
        ...

    @property
    def memory_type(self) -> str:
        """Type of memory: 'episodic', 'semantic', 'behavioral', or 'emotional'."""
        ...

    def to_dict(self) -> Dict[str, Any]:
        """Convert memory node details to JSON dictionary representation."""
        ...


class IMemoryDecayManager(Protocol):
    """Protocol for calculating memory fading, natural forgetting, and socially believable recall limits."""

    def calculate_decayed_importance(self, base_importance: float, updated_at: float, access_count: int) -> float:
        """Apply forgetting-curve decay to determine the active recall importance of a memory node."""
        ...

    def is_forgotten(self, decayed_importance: float, threshold: float = 0.15) -> bool:
        """Evaluate if a memory node is naturally forgotten/faded from active recall list."""
        ...


class IMemoryRetrievalEngine(Protocol):
    """Protocol for memory search, contextual recall, and semantic indexing queries."""

    async def retrieve_contextual_memories(
        self,
        query: str,
        active_context: Dict[str, Any],
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """Search and filter memories relevant to the user query and active focus state."""
        ...

    async def find_semantic_links(self, memory_id: str) -> List[Tuple[str, str, float]]:
        """Query linked memory nodes: returns list of (target_id, relationship_type, strength)."""
        ...


class IMemoryManager(Protocol):
    """Unified coordinating engine managing short-to-long term consolidation and reinforcement."""

    async def record_episodic_memory(self, event_summary: str, details: str, emotional_tone: str, importance: float) -> str:
        """Create and store a concrete specific event record in episodic memory."""
        ...

    async def record_semantic_fact(self, key: str, value: str, confidence: float) -> str:
        """Create and store a generalized conceptual fact node in semantic memory."""
        ...

    async def trigger_consolidation_cycle(self) -> int:
        """Formulate concepts, merge contradictions, and compress short-term observations into long-term nodes."""
        ...
