"""
Memory Architecture for VERONICA.
Exposes episodic, semantic, behavioral, and emotional memories,
forgetting managers, and contextual retrieval engines.
"""

from __future__ import annotations
from veronica.memory.interfaces import IMemoryNode, IMemoryDecayManager, IMemoryRetrievalEngine, IMemoryManager
from veronica.memory.models import UnifiedMemoryNode, EpisodicMemoryNode, SemanticMemoryNode, BehavioralMemoryNode, EmotionalMemoryNode, MemoryRelation, InitiativeRecord
from veronica.memory.decay import VeronicaMemoryDecayManager
from veronica.memory.retrieval import VeronicaMemoryRetrievalEngine
from veronica.memory.engine import VeronicaMemoryEngine

__all__ = [
    "IMemoryNode",
    "IMemoryDecayManager",
    "IMemoryRetrievalEngine",
    "IMemoryManager",
    "UnifiedMemoryNode",
    "EpisodicMemoryNode",
    "SemanticMemoryNode",
    "BehavioralMemoryNode",
    "EmotionalMemoryNode",
    "MemoryRelation",
    "InitiativeRecord",
    "VeronicaMemoryDecayManager",
    "VeronicaMemoryRetrievalEngine",
    "VeronicaMemoryEngine",
]
