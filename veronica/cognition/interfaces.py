"""
Interface protocols for VERONICA's Cognitive Modeling and Thought Ingestion System.
Defines dynamic state tracking, stress estimation, and cognitive thought loop parameters.
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional, Protocol
from veronica.cognition.models import UserStateModel, CognitiveThought


class ICognitiveStateTracker(Protocol):
    """Protocol for tracking context, calculating stress/focus metrics, and updating the User State Model."""

    async def update_user_state(self, observations: List[Dict[str, Any]]) -> UserStateModel:
        """Process recent observations and compute probabilistic focus, stress, fatigue, and frustration metrics."""
        ...

    async def get_current_state(self) -> UserStateModel:
        """Retrieve the cached active User State Model."""
        ...


class IGoalInferenceEngine(Protocol):
    """Protocol for inferring probable user intent, goal states, and current focus rhythms."""

    def infer_probable_goals(self, observations: List[Dict[str, Any]]) -> Tuple[str, float]:
        """Analyze recent command histories and editor logs to infer active goal and confidence score."""
        ...


class IInternalThoughtEngine(Protocol):
    """Protocol for the periodic thought reflection scheduler and cognitive thought loops."""

    async def reflect(self) -> Optional[CognitiveThought]:
        """Trigger an internal reflection thought cycle, evaluate patterns, and update personality baselines."""
        ...

    async def record_thought(self, thought: CognitiveThought) -> None:
        """Persist a formulated internal thought node into memory indices."""
        ...
from typing import Tuple
