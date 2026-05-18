"""
Autonomous Initiative and Proactivity System for VERONICA.
Exposes engines, rule engines, priorities, and candidates.
"""

from __future__ import annotations
from veronica.initiative.interfaces import IInterruptionSystem, IInitiativeScorer, IOpportunityDetector
from veronica.initiative.models import InterruptionPriority, InitiativeCandidate
from veronica.initiative.rules import VeronicaBehavioralTriggerEngine
from veronica.initiative.engine import VeronicaInitiativeEngine

__all__ = [
    "IInterruptionSystem",
    "IInitiativeScorer",
    "IOpportunityDetector",
    "InterruptionPriority",
    "InitiativeCandidate",
    "VeronicaBehavioralTriggerEngine",
    "VeronicaInitiativeEngine",
]
