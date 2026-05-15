import time
import logging
from datetime import datetime
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class TemporalEngine:
    """Tracks time-based patterns and routines (Phase 2)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.Temporal")
        self.current_context = "unknown"

    def start(self):
        # We can poll time or react to state updates
        bus.subscribe(EnvTopics.STATE_UPDATED, self._on_state_update)
        self.logger.info("Temporal Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.STATE_UPDATED, self._on_state_update)

    def _on_state_update(self, event: Event):
        now = datetime.now()
        hour = now.hour
        
        old_context = self.current_context
        
        # Simple routine heuristics
        if 0 <= hour <= 5:
            self.current_context = "late_night"
        elif 9 <= hour <= 17:
            self.current_context = "work_hours"
        elif 18 <= hour <= 23:
            self.current_context = "evening_routine"
        else:
            self.current_context = "early_morning"

        # Check for unusual activity
        activity = event.payload.get("current_activity")
        if self.current_context == "late_night" and activity == "coding":
            # Routine detection: "Boss usually codes late at night"
            # In a real system, we'd check history
            pass

        if self.current_context != old_context:
            bus.publish(EnvTopics.ROUTINE_DETECTED, {"context": self.current_context})
