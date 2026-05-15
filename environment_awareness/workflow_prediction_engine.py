import logging
import time
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class WorkflowPredictionEngine:
    """Predicts probable user intent and next actions (Phase 3)."""
    def __init__(self, habit_engine):
        self.logger = logging.getLogger("EnvAwareness.Prediction")
        self.habit_engine = habit_engine
        self.predicted_intent = None

    def start(self):
        bus.subscribe(EnvTopics.STATE_UPDATED, self._on_state_update)
        self.logger.info("Workflow Prediction Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.STATE_UPDATED, self._on_state_update)

    def _on_state_update(self, event: Event):
        state = event.payload
        curr_app = state.get("active_app")
        hour = time.localtime().tm_hour
        
        # 1. Habit-based prediction
        likely_next = self.habit_engine.get_frequent_next_app(curr_app)
        typical_activity = self.habit_engine.get_typical_activity(hour)
        
        # 2. Logic-based prediction
        intent = self._derive_intent(state, likely_next, typical_activity)
        
        if intent != self.predicted_intent:
            self.predicted_intent = intent
            bus.publish(EnvTopics.INTENT_PREDICTED, {
                "intent": intent,
                "confidence": 0.7 # Placeholder confidence
            })

    def _derive_intent(self, state, likely_next, typical_activity):
        curr_app = state.get("active_app", "").lower()
        
        if "code" in curr_app or "vs code" in curr_app:
            return "starting_development_session"
        if "chrome" in curr_app and state.get("browser_domain") == "github.com":
            return "code_review"
        if typical_activity == "coding" and curr_app == "explorer":
            return "locating_project_files"
            
        return "neutral"
