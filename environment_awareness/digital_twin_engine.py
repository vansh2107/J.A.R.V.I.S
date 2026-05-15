import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics
from .environment_models import DigitalTwin

class DigitalTwinEngine:
    """Maintains a live world model of the user (Phase 5)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.DigitalTwin")
        self.state_aggregator = state_aggregator
        self.twin = DigitalTwin()

    def start(self):
        bus.subscribe(EnvTopics.STATE_UPDATED, self._on_state_update)
        self.logger.info("Digital Twin Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.STATE_UPDATED, self._on_state_update)

    def _on_state_update(self, event: Event):
        state = self.state_aggregator.get_state()
        
        # Infer Digital Twin metrics
        self.twin.current_goal = self._infer_goal(state)
        self.twin.stress_probability = self._infer_stress(state)
        self.twin.engagement_level = state.focus_score
        
        # Publish internal twin update (can be picked up by orchestrator)
        bus.publish("env.twin_updated", self.twin.__dict__)

    def _infer_goal(self, state):
        if state.predicted_intent == "starting_development_session":
            return "writing_code"
        return "unknown"

    def _infer_stress(self, state):
        stress = 0.0
        if state.tab_switch_rate > 10: stress += 0.3
        if state.system_health == "degraded": stress += 0.2
        if state.attention_level < 0.5: stress += 0.3
        return min(1.0, stress)
