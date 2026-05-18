"""
Cognitive Observation models for VERONICA.
Defines rich data structures representing high-fidelity normalized cognitive events
rather than basic, flat string-based logging formats.
"""

from __future__ import annotations
import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List


@dataclass
class CognitiveObservation:
    """Represents a structured, normalized cognitive observation event processed by VERONICA."""
    source: str
    category: str
    context: Dict[str, Any]
    importance_score: float = 0.5
    emotional_weight: float = 0.0
    relevance_score: float = 0.5
    persistence_level: str = "short_term"  # "transient", "short_term", "long_term"
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)
    tags: List[str] = field(default_factory=list)
    temporal_metadata: Dict[str, Any] = field(default_factory=dict)
    consolidated: int = 0  # 0 = False, 1 = True (SQLite compatibility)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> CognitiveObservation:
        """Hydrate a model from serialized dictionary format."""
        return cls(
            source=data["source"],
            category=data["category"],
            context=data.get("context", {}),
            importance_score=data.get("importance_score", 0.5),
            emotional_weight=data.get("emotional_weight", 0.0),
            relevance_score=data.get("relevance_score", 0.5),
            persistence_level=data.get("persistence_level", "short_term"),
            id=data.get("id") or str(uuid.uuid4()),
            timestamp=data.get("timestamp") or time.time(),
            tags=data.get("tags", []),
            temporal_metadata=data.get("temporal_metadata", {}),
            consolidated=data.get("consolidated", 0)
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert standard dataclass representation to dictionary form."""
        return asdict(self)

    @classmethod
    def from_db_row(cls, row: Dict[str, Any]) -> CognitiveObservation:
        """Map generic SQLite/Postgres parameters out of dynamic payload objects."""
        payload_str = row.get("payload", "{}")
        try:
            payload = json.loads(payload_str) if isinstance(payload_str, str) else payload_str
        except json.JSONDecodeError:
            payload = {}

        # Combine payload content with direct columns
        return cls(
            source=payload.get("source", "unknown"),
            category=row.get("observation_type", "general"),
            context=payload.get("context", {}),
            importance_score=row.get("importance", payload.get("importance_score", 0.5)),
            emotional_weight=payload.get("emotional_weight", 0.0),
            relevance_score=payload.get("relevance_score", 0.5),
            persistence_level=payload.get("persistence_level", "short_term"),
            id=row.get("id", payload.get("id", str(uuid.uuid4()))),
            timestamp=row.get("timestamp", payload.get("timestamp", time.time())),
            tags=payload.get("tags", []),
            temporal_metadata=payload.get("temporal_metadata", {}),
            consolidated=row.get("consolidated", 0)
        )

    def to_db_row(self) -> Dict[str, Any]:
        """Format model back into a flat row object matching veronica_observations database schema."""
        # Convert internal values into payload string
        payload = {
            "source": self.source,
            "context": self.context,
            "importance_score": self.importance_score,
            "emotional_weight": self.emotional_weight,
            "relevance_score": self.relevance_score,
            "persistence_level": self.persistence_level,
            "tags": self.tags,
            "temporal_metadata": self.temporal_metadata
        }
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "observation_type": self.category,
            "payload": json.dumps(payload),
            "importance": self.importance_score,
            "consolidated": self.consolidated
        }
