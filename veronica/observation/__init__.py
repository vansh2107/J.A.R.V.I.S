"""
Observation Nervous Ingestion System for VERONICA.
Exposes pipelines, models, scorers, and event normalizers.
"""

from __future__ import annotations
from veronica.observation.interfaces import IObservationPipeline, IObservationScorer, ISourceAdapter
from veronica.observation.models import CognitiveObservation
from veronica.observation.scoring import VeronicaObservationScorer
from veronica.observation.adapters import VeronicaEventNormalizer
from veronica.observation.pipeline import VeronicaObservationPipeline

__all__ = [
    "IObservationPipeline",
    "IObservationScorer",
    "ISourceAdapter",
    "CognitiveObservation",
    "VeronicaObservationScorer",
    "VeronicaEventNormalizer",
    "VeronicaObservationPipeline",
]
