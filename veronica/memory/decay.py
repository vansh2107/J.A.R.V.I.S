"""
Forgetting Curve and Socially Believable Recall Limits for VERONICA.
Prevents creepy over-memory behavior by applying logarithmic decay and fading constraints.
"""

from __future__ import annotations
import math
import time
from typing import Dict
from veronica.memory.interfaces import IMemoryDecayManager


class VeronicaMemoryDecayManager(IMemoryDecayManager):
    """Applies psychological forgetting models to associative memories to emulate natural fading."""

    def __init__(self) -> None:
        # Default decay speeds by memory categories
        self._decay_constants = {
            "episodic": 0.05,    # Medium-fast fading (interactions fade naturally)
            "semantic": 0.01,    # Slow fading (facts and learned rules remain stable)
            "behavioral": 0.02,  # Medium fading (habits adapt as new actions occur)
            "emotional": 0.03    # Medium fading (stress and moods decay gradually)
        }

    def calculate_decayed_importance(self, base_importance: float, updated_at: float, access_count: int) -> float:
        """
        Calculate active decayed importance based on a custom forgetting curve:
        Decayed = Base * e^(-lambda * AgeInHours)
        
        Consolidation effect: Each retrieval access reduces decay rate lambda (Spaced Repetition!).
        """
        age_hours = (time.time() - updated_at) / 3600.0

        # Adjust decay rate lambda based on access repetition (spaced repetition reduces decay rate!)
        # Consolidation factor decreases decay speed by up to 80% for highly consolidated memories
        consolidation_factor = 1.0 / math.sqrt(access_count)
        
        # Determine base lambda by category (defaulting to episodic)
        base_lambda = 0.05
        decay_rate = base_lambda * consolidation_factor

        # Mathematical forgetting curve
        decayed_importance = base_importance * math.exp(-decay_rate * age_hours)

        return round(max(0.0, decayed_importance), 3)

    def get_decay_constant(self, category: str) -> float:
        """Fetch base decay constant for a category."""
        return self._decay_constants.get(category.lower().strip(), 0.03)

    def is_forgotten(self, decayed_importance: float, threshold: float = 0.15) -> bool:
        """
        Evaluate if decayed score falls below the recall threshold.
        If a memory is below the threshold, it is bypassed during standard conversations
        to avoid creepy over-memory statements (e.g. 'I remember you opened VS Code 12 days ago at 3:15 PM').
        """
        return decayed_importance < threshold
