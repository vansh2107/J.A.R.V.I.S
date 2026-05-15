import logging
import time
from collections import Counter
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class HabitLearningEngine:
    """Learns user routines and app pairings (Phase 3)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.HabitLearning")
        self.app_sequences = [] # List of (app1, app2) transitions
        self.routine_history = Counter() # (hour, activity) -> count

    def start(self):
        bus.subscribe(EnvTopics.APP_CHANGED, self._on_app_changed)
        bus.subscribe(EnvTopics.ACTIVITY_CLASSIFIED, self._on_activity)
        self.logger.info("Habit Learning Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.APP_CHANGED, self._on_app_changed)
        bus.unsubscribe(EnvTopics.ACTIVITY_CLASSIFIED, self._on_activity)

    def _on_app_changed(self, event: Event):
        prev_app = event.payload.get("from")
        curr_app = event.payload.get("to")
        if prev_app and curr_app:
            self.app_sequences.append((prev_app, curr_app))
            if len(self.app_sequences) > 100:
                self.app_sequences.pop(0)

    def _on_activity(self, event: Event):
        activity = event.payload.get("name")
        if activity == "unknown": return
        
        hour = time.localtime().tm_hour
        self.routine_history[(hour, activity)] += 1

    def get_frequent_next_app(self, current_app):
        """Predicts the next app based on current app history."""
        followers = [pair[1] for pair in self.app_sequences if pair[0] == current_app]
        if not followers: return None
        return Counter(followers).most_common(1)[0][0]

    def get_typical_activity(self, hour):
        """Returns the most common activity for a given hour."""
        relevant = {k: v for k, v in self.routine_history.items() if k[0] == hour}
        if not relevant: return None
        return max(relevant, key=relevant.get)[1]
