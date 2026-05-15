import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class EmbodiedBehaviorEngine:
    """Adapts JARVIS's Manifestation (Voice/HUD) to physical conditions (Phase 6)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.EmbodiedBehavior")
        self.state_aggregator = state_aggregator

    def start(self):
        bus.subscribe(EnvTopics.ADAPTIVE_RESPONSE_SUGGESTED, self._on_response_suggested)
        self.logger.info("Embodied Behavior Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.ADAPTIVE_RESPONSE_SUGGESTED, self._on_response_suggested)

    def _on_response_suggested(self, event: Event):
        state = self.state_aggregator.get_state()
        
        # Room-Aware adaptation
        if state.room.state == "conversational":
            # Avoid speaking if someone else is talking
            event.payload["mode"] = "hud"
            self.logger.debug("Embodied Adaptation: Preference shifted to HUD due to conversation.")
        
        elif state.room.mode == "sleep":
            # Soften behavior
            event.payload["mode"] = "hud"
            self.logger.debug("Embodied Adaptation: Preference shifted to HUD due to sleep mode.")
            
        # Add lighting-aware visual intensity adjustments here (for HUD)
