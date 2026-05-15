import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class ProactiveAssistanceEngine:
    """Orchestrates high-level proactive suggestions (Phase 3)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.Proactive")
        self.state_aggregator = state_aggregator

    def start(self):
        bus.subscribe(EnvTopics.INTENT_PREDICTED, self._on_intent)
        bus.subscribe(EnvTopics.AUTONOMOUS_ACTION_EXECUTED, self._on_executed)
        self.logger.info("Proactive Assistance Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.INTENT_PREDICTED, self._on_intent)
        bus.unsubscribe(EnvTopics.AUTONOMOUS_ACTION_EXECUTED, self._on_executed)

    def _on_intent(self, event: Event):
        intent = event.payload.get("intent")
        if intent == "starting_development_session":
            # Potential for future complex logic here
            pass

    def _on_executed(self, event: Event):
        # Notify user of silent background actions
        action = event.payload.get("action")
        self.logger.debug(f"Action executed autonomously: {action}")
        # We don't necessarily want to ping the user for every silent action
        # as that would be annoying. Transparency Log is better.
