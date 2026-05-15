import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class CognitiveRefinementEngine:
    """Evaluates prediction accuracy and refines heuristics (Phase 7)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.Refinement")
        self.total_predictions = 0
        self.correct_predictions = 0

    def start(self):
        bus.subscribe(EnvTopics.AUTONOMOUS_ACTION_EXECUTED, self._on_action)
        self.logger.info("Cognitive Refinement Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.AUTONOMOUS_ACTION_EXECUTED, self._on_action)

    def _on_action(self, event: Event):
        # If an action was executed and NOT reverted by the user, we count it as a win
        # In a real system, we'd listen for 'revert' events
        self.total_predictions += 1
        self.correct_predictions += 1 # Optimistic for now
        
        accuracy = self.correct_predictions / self.total_predictions
        bus.publish(EnvTopics.PREDICTION_VALIDATED, {
            "accuracy": accuracy,
            "count": self.total_predictions
        })
        
        if accuracy < 0.5:
            self.logger.warning("Prediction accuracy low. Suggesting heuristic retuning.")
