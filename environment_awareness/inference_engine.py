import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class InferenceEngine:
    """The high-level brain for contextual understanding (Phase 2)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.Inference")
        self.state_aggregator = state_aggregator

    def start(self):
        bus.subscribe(EnvTopics.STATE_UPDATED, self._on_state_update)
        self.logger.info("Inference Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.STATE_UPDATED, self._on_state_update)

    def _on_state_update(self, event: Event):
        state = self.state_aggregator.get_state()
        
        # Probable Intent Inference
        intent = self._infer_intent(state)
        
        # State transitions
        # (e.g. from desktop to phone)
        pass

    def _infer_intent(self, state):
        if state.cognitive_state == "deep_work" and state.current_activity == "coding":
            return "productive_flow"
        if state.current_activity == "researching" and state.tab_switch_rate > 5:
            return "information_gathering"
        if state.idle and state.media_playing:
            return "passive_consumption"
        return "neutral"
