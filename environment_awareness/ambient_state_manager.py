import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class AmbientStateManager:
    """Manages high-level environmental modes like 'Meeting' or 'Focus' (Phase 6)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.AmbientState")
        self.state_aggregator = state_aggregator
        self.current_mode = "normal"

    def start(self):
        bus.subscribe(EnvTopics.STATE_UPDATED, self._on_state_update)
        self.logger.info("Ambient State Manager started")

    def stop(self):
        bus.unsubscribe(EnvTopics.STATE_UPDATED, self._on_state_update)

    def _on_state_update(self, event: Event):
        state = self.state_aggregator.get_state()
        
        new_mode = "normal"
        
        if state.physical_presence == "in_conversation":
            new_mode = "meeting"
        elif state.current_activity == "gaming":
            new_mode = "gaming"
        elif state.cognitive_state == "deep_work":
            new_mode = "focus"
            
        if new_mode != self.current_mode:
            self.current_mode = new_mode
            bus.publish(EnvTopics.ROOM_MODE_CHANGED, {"mode": self.current_mode})
            self.logger.info(f"Room mode shifted to {self.current_mode}")
