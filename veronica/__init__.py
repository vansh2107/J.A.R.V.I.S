"""
VERONICA: Autonomous AI Companion Subsystem.
Provides adaptive personality, context persistent memory, cognitive thought generation, and autonomous initiative.
"""

from __future__ import annotations
from veronica.config import VeronicaConfig
from veronica.logging import VeronicaLogger
from veronica.di import VeronicaDI, container
from veronica.interfaces import ILifecycle, IDatabase, IEventBus, ICognitiveEngine, IBehavioralEngine, IInitiativeEngine, IMemoryEngine
from veronica.db import VeronicaDatabase
from veronica.event_bus import VeronicaEventBusBridge
from veronica.lifecycle import VeronicaLifecycleManager
from veronica.orchestrator import VeronicaOrchestrator, orchestrator
from veronica.memory.engine import VeronicaMemoryEngine
from veronica.cognition.engine import VeronicaCognitiveEngine
from veronica.behavior.engine import VeronicaBehavioralEngine
from veronica.initiative.engine import VeronicaInitiativeEngine
from veronica.multimodal import VisualFrameContext, AudioVocalContext, VeronicaMultimodalProcessor
from veronica.observation.pipeline import VeronicaObservationPipeline
from veronica.observation.interfaces import IObservationPipeline
from veronica.observation.models import CognitiveObservation
from veronica.integration import VeronicaIntegrationCoordinator, integration_coordinator

__version__ = "1.0.0"

__all__ = [
    "VeronicaConfig",
    "VeronicaLogger",
    "VeronicaDI",
    "container",
    "ILifecycle",
    "IDatabase",
    "IEventBus",
    "ICognitiveEngine",
    "IBehavioralEngine",
    "IInitiativeEngine",
    "IMemoryEngine",
    "VeronicaDatabase",
    "VeronicaEventBusBridge",
    "VeronicaLifecycleManager",
    "VeronicaOrchestrator",
    "orchestrator",
    "VeronicaMemoryEngine",
    "VeronicaCognitiveEngine",
    "VeronicaBehavioralEngine",
    "VeronicaInitiativeEngine",
    "VisualFrameContext",
    "AudioVocalContext",
    "VeronicaMultimodalProcessor",
    "VeronicaObservationPipeline",
    "IObservationPipeline",
    "CognitiveObservation",
    "VeronicaIntegrationCoordinator",
    "integration_coordinator",
]
