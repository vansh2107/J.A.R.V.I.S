"""
Cognitive Modeling and Internal Thought System for VERONICA.
Exposes trackers, models, goal inference engines, and thought loops.
"""

from __future__ import annotations
from veronica.cognition.interfaces import ICognitiveStateTracker, IGoalInferenceEngine, IInternalThoughtEngine
from veronica.cognition.models import UserStateModel, CognitiveThought
from veronica.cognition.tracker import VeronicaCognitiveStateTracker
from veronica.cognition.engine import VeronicaCognitiveEngine

__all__ = [
    "ICognitiveStateTracker",
    "IGoalInferenceEngine",
    "IInternalThoughtEngine",
    "UserStateModel",
    "CognitiveThought",
    "VeronicaCognitiveStateTracker",
    "VeronicaCognitiveEngine",
]
