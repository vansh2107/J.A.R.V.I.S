import logging
import time
from collections import defaultdict
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class LongTermBehaviorModel:
    """Aggregates daily/weekly data to identify focus peaks (Phase 4)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.BehaviorModel")
        self.focus_history = defaultdict(list) # hour -> list of focus scores
        self.last_observation = 0

    def start(self):
        bus.subscribe(EnvTopics.FOCUS_SCORE_CHANGED, self._on_focus_update)
        self.logger.info("Long-Term Behavior Model started")

    def stop(self):
        bus.unsubscribe(EnvTopics.FOCUS_SCORE_CHANGED, self._on_focus_update)

    def _on_focus_update(self, event: Event):
        now = time.time()
        if now - self.last_observation < 60: # Sample once per minute
            return
            
        score = event.payload.get("score", 1.0)
        hour = time.localtime().tm_hour
        self.focus_history[hour].append(score)
        self.last_observation = now

    def get_peak_focus_hour(self):
        averages = {h: sum(scores)/len(scores) for h, scores in self.focus_history.items() if scores}
        if not averages: return None
        return max(averages, key=averages.get)

    def detect_degradation(self, current_hour, current_score):
        """Returns True if current focus is significantly below historical average for this hour."""
        history = self.focus_history.get(current_hour)
        if not history or len(history) < 10: return False
        
        avg = sum(history) / len(history)
        if current_score < avg * 0.7:
            return True
        return False
