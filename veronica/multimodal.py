"""
Multimodal input processors and extension hooks for VERONICA.
Allows future integrations to feed desktop vision embeddings, voice characteristics,
and environmental audio directly into the cognitive observation stream.
"""

from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from veronica.di import container
from veronica.interfaces import ICognitiveEngine
from veronica.logging import VeronicaLogger


@dataclass
class VisualFrameContext:
    """Represents a structured visual screen context or camera frame description."""
    timestamp: float = field(default_factory=time.time)
    source: str = "desktop_screenshot"
    ocr_text_extracted: str = ""
    detected_elements: List[str] = field(default_factory=list)
    image_embedding_vector: Optional[List[float]] = None
    annotated_summary: str = ""


@dataclass
class AudioVocalContext:
    """Represents voice analysis and speech dynamics."""
    timestamp: float = field(default_factory=time.time)
    speech_rate_words_min: float = 0.0
    spectral_centroid: float = 0.0
    detected_emotion: str = "neutral"
    confidence: float = 1.0


class VeronicaMultimodalProcessor:
    """Extension hub to parse visual/vocal features and convert them into short-term observations."""

    def __init__(self) -> None:
        self._cognition: Optional[ICognitiveEngine] = None

    def _get_cognition(self) -> ICognitiveEngine:
        if self._cognition is None:
            self._cognition = container.resolve(ICognitiveEngine)
        return self._cognition

    async def ingest_visual_frame(self, frame: VisualFrameContext) -> str:
        """Process visual input context from screen overlays or cameras.

        Saves OCR details and frame element detections directly into short-term observations.
        """
        payload = {
            "source": frame.source,
            "ocr_text": frame.ocr_text_extracted[:500],  # Truncate to save db space
            "detected_elements": frame.detected_elements,
            "has_embedding": frame.image_embedding_vector is not None,
            "visual_summary": frame.annotated_summary
        }
        
        # Screen analysis is high-priority context!
        obs_id = await self._get_cognition().register_observation(
            obs_type="visual_frame_captured",
            payload=payload,
            importance=0.75
        )
        
        VeronicaLogger.debug(
            f"Multimodal: Ingested visual frame from '{frame.source}'. "
            f"Detected {len(frame.detected_elements)} elements."
        )
        return obs_id

    async def ingest_vocal_dynamics(self, audio: AudioVocalContext) -> str:
        """Process microphone speech dynamics.

        Enables VERONICA to detect stress, excitement, or hesitation and adapt her personality warmth accordingly.
        """
        payload = {
            "speech_rate": audio.speech_rate_words_min,
            "spectral_centroid": audio.spectral_centroid,
            "vocal_emotion": audio.detected_emotion,
            "confidence": audio.confidence
        }
        
        obs_id = await self._get_cognition().register_observation(
            obs_type="vocal_dynamics_captured",
            payload=payload,
            importance=0.6
        )

        VeronicaLogger.debug(
            f"Multimodal: Ingested vocal audio. Detected emotion '{audio.detected_emotion}'."
        )
        
        return obs_id
