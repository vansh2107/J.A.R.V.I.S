"""
Dynamic Personality Traits Models for VERONICA.
Maintains the 8-dimensional trait matrix representing dynamic styling parameters.
"""

from __future__ import annotations
from dataclasses import asdict, dataclass


@dataclass
class PersonalityTraits:
    """Represents the core 8D behavioral matrix styling J.A.R.V.I.S's dynamic companion persona."""
    humor_dryness: float = 0.5        # [0.0 - 1.0] Dry/witty humor levels
    formality: float = 0.6            # [0.0 - 1.0] Formal vs casual banter
    verbosity: float = 0.5            # [0.0 - 1.0] Concise vs verbose phrasing
    warmth: float = 0.6               # [0.0 - 1.0] Caring vs cold analytical metrics
    proactivity: float = 0.5          # [0.0 - 1.0] Initiative trigger ratios
    sarcasm_level: float = 0.4        # [0.0 - 1.0] Witty/playful sarcasm indices
    conversational_pacing: float = 0.5# [0.0 - 1.0] Fast active loops vs slow patient cues
    emotional_restraint: float = 0.6  # [0.0 - 1.0] Calm stoic behavior vs sensitive empathy

    def validate_bounds(self) -> None:
        """Enforce strict trait boundaries to prevent extreme or erratic behavioral swings."""
        for field_name in self.__dataclass_fields__:
            val = getattr(self, field_name)
            bounded = max(0.10, min(0.90, val)) # Prevent absolute extremes (0.0 or 1.0) to maintain sanity
            setattr(self, field_name, rounded := round(bounded, 2))

    def to_dict(self) -> dict[str, float]:
        """Convert trait matrix to dictionary format."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PersonalityTraits:
        """Hydrate traits model from generic dictionary configurations."""
        return cls(
            humor_dryness=data.get("humor_dryness", 0.5),
            formality=data.get("formality", 0.6),
            verbosity=data.get("verbosity", 0.5),
            warmth=data.get("warmth", 0.6),
            proactivity=data.get("proactivity", 0.5),
            sarcasm_level=data.get("sarcasm_level", 0.4),
            conversational_pacing=data.get("conversational_pacing", 0.5),
            emotional_restraint=data.get("emotional_restraint", 0.6)
        )
from typing import Any
