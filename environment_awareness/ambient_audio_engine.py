import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class AmbientAudioEngine:
    """Infers room state from ambient noise levels and types (Phase 6)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.AmbientAudio")
        self.noise_history = []

    def start(self):
        bus.subscribe("env.raw.audio_activity", self._on_audio_activity)
        self.logger.info("Ambient Audio Engine started")

    def stop(self):
        bus.unsubscribe("env.raw.audio_activity", self._on_audio_activity)

    def _on_audio_activity(self, event: Event):
        level = event.payload.get("level", 0)
        is_speech = event.payload.get("is_speech", False)
        
        # Room State Inference
        room_state = "quiet"
        if level > 0.5:
            room_state = "loud"
        elif is_speech:
            room_state = "conversational"
        elif level > 0.1:
            room_state = "media"
            
        bus.publish(EnvTopics.AMBIENT_CONDITIONS_CHANGED, {
            "noise_level": level,
            "room_state": room_state,
            "is_quiet": level < 0.1
        })
