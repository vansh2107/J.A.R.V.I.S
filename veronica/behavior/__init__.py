"""
Personality Stability and Adaptive Evolution System for VERONICA.
Exposes engines, baseline trait matrices, and interfaces.
"""

from __future__ import annotations
from veronica.behavior.interfaces import IBehavioralEngine
from veronica.behavior.models import PersonalityTraits
from veronica.behavior.engine import VeronicaBehavioralEngine

__all__ = [
    "IBehavioralEngine",
    "PersonalityTraits",
    "VeronicaBehavioralEngine",
]
