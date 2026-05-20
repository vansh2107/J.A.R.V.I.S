"""
Episodic, Semantic, Behavioral, and Emotional memory schemas for VERONICA.
Incorporates vector-compatible embedding slots and directed semantic linking relationships.
"""

from __future__ import annotations
import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class MemoryRelation:
    """Represents a directed link/relationship between two cognitive memory nodes."""
    target_id: str
    relation_type: str  # e.g., "belongs_to", "caused_by", "associated_with", "contradicts"
    strength: float = 0.5  # Link weight [0.0 - 1.0]


@dataclass
class UnifiedMemoryNode:
    """The base structure representing any node in VERONICA's associative memory network."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    memory_type: str = "semantic"  # "episodic", "semantic", "behavioral", "emotional"
    summary: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    importance: float = 0.5
    access_count: int = 1
    last_accessed_at: float = field(default_factory=time.time)
    
    # Embedding-ready abstractions for future RAG / semantic vector matches
    embedding: Optional[List[float]] = None
    
    # Associative neural-net link graph
    semantic_links: List[MemoryRelation] = field(default_factory=list)

    @classmethod
    def from_db_row(cls, row: Dict[str, Any]) -> UnifiedMemoryNode:
        """Parse concrete memory node from database columns."""
        details_str = row.get("details", "{}")
        try:
            details_payload = json.loads(details_str) if isinstance(details_str, str) else details_str
        except json.JSONDecodeError:
            details_payload = {}

        # De-serialize relations and embeddings out of details JSON payload
        links_data = details_payload.get("_semantic_links", [])
        semantic_links = [
            MemoryRelation(
                target_id=l["target_id"],
                relation_type=l["relation_type"],
                strength=l.get("strength", 0.5)
            )
            for l in links_data
        ]
        
        # Pop system attributes out of details
        clean_details = dict(details_payload)
        clean_details.pop("_semantic_links", None)
        embedding = clean_details.pop("_embedding", None)

        return cls(
            id=row["id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            memory_type=row.get("category", "semantic"),
            summary=row["summary"],
            details=clean_details,
            importance=row.get("importance", 0.5),
            access_count=row.get("access_count", 1),
            last_accessed_at=row.get("last_accessed_at", time.time()),
            embedding=embedding,
            semantic_links=semantic_links
        )

    def to_db_row(self) -> Dict[str, Any]:
        """Convert dynamic node parameters into a serialized flat database row."""
        # Inject embeddings and links directly into details JSON to preserve schema
        payload = dict(self.details)
        payload["_semantic_links"] = [asdict(l) for l in self.semantic_links]
        if self.embedding is not None:
            payload["_embedding"] = self.embedding

        return {
            "id": self.id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "category": self.memory_type,
            "summary": self.summary,
            "details": json.dumps(payload),
            "importance": self.importance,
            "access_count": self.access_count,
            "last_accessed_at": self.last_accessed_at
        }


# --- High-Fidelity Type Implementations ---

class EpisodicMemoryNode(UnifiedMemoryNode):
    """Represents a specific event or conversation interaction."""
    
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.memory_type = "episodic"

    @property
    def event_time(self) -> float:
        return self.details.get("event_time", self.created_at)

    @property
    def dialogue_snippet(self) -> str:
        return self.details.get("dialogue", "")


class SemanticMemoryNode(UnifiedMemoryNode):
    """Represents facts, conceptual rules, and preferences learned about the user."""
    
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.memory_type = "semantic"

    @property
    def fact_key(self) -> str:
        return self.details.get("fact_key", "")

    @property
    def confidence_score(self) -> float:
        return self.details.get("confidence", 1.0)


class BehavioralMemoryNode(UnifiedMemoryNode):
    """Represents routine, workflow habits, and system usage profiles over time."""
    
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.memory_type = "behavioral"

    @property
    def routine_pattern(self) -> Dict[str, Any]:
        return self.details.get("routine", {})


class EmotionalMemoryNode(UnifiedMemoryNode):
    """Represents emotional sentiment weights and stressors linked to tools or events."""
    
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.memory_type = "emotional"

    @property
    def average_stress_level(self) -> float:
        return self.details.get("average_stress", 0.0)


@dataclass
class InitiativeRecord:
    """Represents a logged initiative suggestion record in the database."""
    initiative_type: str
    suggestion: str
    context_snapshot: Dict[str, Any]
    user_response: str = "no_response"
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)

    def to_row(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "initiative_type": self.initiative_type,
            "suggestion": self.suggestion,
            "user_response": self.user_response,
            "context_snapshot": json.dumps(self.context_snapshot)
        }

