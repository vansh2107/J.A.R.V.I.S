"""
Interface protocols for VERONICA's Personality Stability and Adaptive Evolution Engine.
Defines dynamic traits tracking, baseline drift constraints, and tone generators.
"""

from __future__ import annotations
from typing import Any, Dict, Protocol


class IBehavioralEngine(Protocol):
    """Protocol for dynamic personality styling, dynamic drift decay, and tone generation."""

    async def get_personality_profile(self) -> Dict[str, float]:
        """Fetch the current values of all dynamic personality traits."""
        ...

    async def drift_personality(self, trigger: str, magnitude: float) -> None:
        """Apply temporary drift offsets to active traits based on context/user triggers."""
        ...

    async def generate_prompt_augment(self) -> str:
        """Convert dynamic personality scores into explicit tone prompt instructions for J.A.R.V.I.S."""
        ...

    async def evolve_personality_baselines(self) -> None:
        """Triggered periodically to slowly adapt baseline traits toward user habits (slow evolution)."""
        ...
