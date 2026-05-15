import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class CognitiveOrchestrator:
    """The central nervous system of the JARVIS Cognitive OS (Phase 5)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.Orchestrator")
        self.state_aggregator = state_aggregator

    def start(self):
        bus.subscribe(EnvTopics.STATE_UPDATED, self._on_state_update)
        bus.subscribe(EnvTopics.SYSTEM_WARNING, self._on_warning)
        self.logger.info("Cognitive Orchestrator started")

    def stop(self):
        bus.unsubscribe(EnvTopics.STATE_UPDATED, self._on_state_update)
        bus.unsubscribe(EnvTopics.SYSTEM_WARNING, self._on_warning)

    def _on_state_update(self, event: Event):
        state = self.state_aggregator.get_state()
        
        # Conflict Resolution & Prioritization
        if state.cognitive_state == "deep_work":
            # In deep work, prioritize "Silence" over everything except critical alerts
            pass

    def _on_warning(self, event: Event):
        state = self.state_aggregator.get_state()
        priority = event.payload.get("priority", "low")
        
        # If user is in deep work, downgrade low-priority warnings to HUD only
        if state.cognitive_state == "deep_work" and priority != "critical":
            event.payload["mode"] = "hud"
            bus.publish(EnvTopics.COGNITIVE_ORCHESTRATION_UPDATE, {
                "decision": "downgraded_warning_to_hud",
                "original_event": event.payload
            })
