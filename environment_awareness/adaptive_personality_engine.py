import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class AdaptivePersonalityEngine:
    """Adjusts JARVIS's tone and verbosity based on context (Phase 4)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.Personality")
        self.state_aggregator = state_aggregator
        self.current_mode = "operational"

    def start(self):
        bus.subscribe(EnvTopics.STATE_UPDATED, self._on_state_update)
        self.logger.info("Adaptive Personality Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.STATE_UPDATED, self._on_state_update)

    def _on_state_update(self, event: Event):
        state = self.state_aggregator.get_state()
        
        old_mode = self.current_mode
        
        # Derive mode
        if state.cognitive_state == "deep_work":
            self.current_mode = "operational" # Concise, silent
        elif state.idle:
            self.current_mode = "ambient" # Observational
        elif state.current_activity == "gaming":
            self.current_mode = "relaxed"
        elif state.system_health == "degraded":
            self.current_mode = "alert"
            
        if self.current_mode != old_mode:
            bus.publish(EnvTopics.PERSONALITY_MODE_CHANGED, {
                "from": old_mode,
                "to": self.current_mode
            })
            self.logger.info(f"Personality shifted to {self.current_mode} mode")

    def get_style_hints(self):
        """Returns hints for speech/HUD generation based on mode."""
        if self.current_mode == "operational":
            return {"verbosity": "low", "tone": "precise", "delivery": "hud"}
        if self.current_mode == "ambient":
            return {"verbosity": "medium", "tone": "observational", "delivery": "hud"}
        if self.current_mode == "relaxed":
            return {"verbosity": "medium", "tone": "lighthearted", "delivery": "voice"}
        if self.current_mode == "alert":
            return {"verbosity": "high", "tone": "urgent", "delivery": "voice"}
        return {"verbosity": "medium", "tone": "neutral", "delivery": "hud"}
