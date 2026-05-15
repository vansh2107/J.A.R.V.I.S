import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class AmbientPresenceEngine:
    """Manages 'Intelligent Silence' and subtle ambient awareness (Phase 11)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.AmbientPresence")
        self.state_aggregator = state_aggregator

    def start(self):
        bus.subscribe(EnvTopics.STATE_UPDATED, self._on_state_update)
        self.logger.info("Ambient Presence Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.STATE_UPDATED, self._on_state_update)

    def _on_state_update(self, event: Event):
        state = self.state_aggregator.get_state()
        
        # Logic for "Subtle Reactions"
        if state.cognitive_state == "deep_work" and state.system_health != "stable":
            # Don't speak about system health during deep work, just HUD
            bus.publish(EnvTopics.AMBIENT_PRESENCE_UPDATE, {
                "manifestation": "subtle_hud",
                "reason": "focus_protection"
            })
        
        # Interaction Pacing
        if state.personality_mode == "ambient":
            # Slow down interaction frequency
            pass
