"""
Interface protocols for VERONICA's Observation Ingestion Nervous System.
Declares decoupling boundaries for adapters, scorers, queues, and processing pipelines.
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional, Protocol
from veronica.observation.models import CognitiveObservation


class IObservationScorer(Protocol):
    """Protocol for calculating cognitive scores on raw and normalized incoming events."""

    def calculate_importance(self, category: str, source: str, context: Dict[str, Any]) -> float:
        """Evaluate raw importance based on event type, severity, and urgency [0.0 - 1.0]."""
        ...

    def calculate_emotional_weight(self, category: str, context: Dict[str, Any]) -> float:
        """Determine potential emotional impact/stress metrics associated with the event [0.0 - 1.0]."""
        ...

    def calculate_relevance(self, category: str, context: Dict[str, Any], active_behavior: Dict[str, float]) -> float:
        """Calculate immediate relevance based on user's active baseline focus [0.0 - 1.0]."""
        ...


class ISourceAdapter(Protocol):
    """Protocol for consuming raw J.A.R.V.I.S and system feeds and mapping them to standardized events."""

    @property
    def source_name(self) -> str:
        """Return the adapter identity identifier."""
        ...

    def normalize(self, raw_data: Dict[str, Any]) -> Optional[CognitiveObservation]:
        """Convert a raw event payload from a source into a structured, validated CognitiveObservation."""
        ...


class IObservationPipeline(Protocol):
    """Protocol for the central ingestion worker queue and background processing state machine."""

    async def ingest(self, source: str, category: str, raw_payload: Dict[str, Any]) -> Optional[str]:
        """Ingest a raw event, normalize it, check filters/cooldowns, and schedule for processing."""
        ...

    async def process_batch(self, observations: List[CognitiveObservation]) -> None:
        """Execute semantic grouping, state updates, and persist a batch of observations."""
        ...
