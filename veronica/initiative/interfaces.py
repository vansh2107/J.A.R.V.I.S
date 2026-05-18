"""
Interface protocols for VERONICA's Autonomous Initiative and Interaction Engine.
Defines priority evaluation, timing, silence intelligence, and feedback loops.
"""

from __future__ import annotations
from typing import Any, Dict, Optional, Protocol, Tuple


class IInterruptionSystem(Protocol):
    """Protocol for checking focus boundaries and validating if an interruption is socially believable."""

    def allows_interruption(self, priority: str, active_user_state: Dict[str, Any]) -> bool:
        """Evaluate focus, fatigue, and frustration parameters to allow or block active interruptions."""
        ...


class IInitiativeScorer(Protocol):
    """Protocol for calculating probabilistic scores for candidate initiatives."""

    def calculate_trigger_score(
        self,
        candidate_category: str,
        proactivity_level: float,
        active_user_state: Dict[str, Any]
    ) -> Tuple[float, bool]:
        """Compute candidate scoring; returns score [0.0 - 1.0] and boolean pass/fail gate."""
        ...


class IOpportunityDetector(Protocol):
    """Protocol for detecting socially acceptable conversational windows and pacing shifts."""

    def is_natural_opportunity(self, active_user_state: Dict[str, Any], idle_seconds: float) -> bool:
        """Check if user states (just idle, completed a unit, context-switch pauses) present a good vocal opportunity."""
        ...
