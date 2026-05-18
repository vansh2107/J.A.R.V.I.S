"""
Initiative Candidate and Interruption Priority Models for VERONICA.
Declares structural schemas representing proactive intervention requests.
"""

from __future__ import annotations
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict


class InterruptionPriority:
    """Interruption urgency classification levels."""
    LOW = "low"            # General context queries (e.g. daily briefings, idle suggestions)
    MEDIUM = "medium"      # Standard tasks reminders or habit notifications
    HIGH = "high"          # Severe fatigue warnings or sleep degradation alerts
    CRITICAL = "critical"  # Hardware warnings (battery critical) or unhandled crashes


@dataclass
class InitiativeCandidate:
    """Represents a candidate suggestion formulated by rules or models before validation."""
    category: str  # "productivity", "wellbeing", "safety", "restoration"
    priority: str  # "low", "medium", "high", "critical"
    suggestion: str
    confidence: float = 0.5
    context_snapshot: Dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Convert candidate values to flat dictionary format."""
        return {
            "id": self.id,
            "category": self.category,
            "priority": self.priority,
            "suggestion": self.suggestion,
            "confidence": self.confidence,
            "context_snapshot": self.context_snapshot,
            "timestamp": self.timestamp
        }
