import time
import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class FocusEngine:
    """Calculates user focus score and cognitive state (Phase 2)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.FocusEngine")
        self.focus_score = 1.0
        self.cognitive_state = "neutral"
        self.last_update = time.time()
        
        # State weights
        self.weights = {
            "tab_switch": -0.05,
            "app_switch": -0.1,
            "typing_consistency": 0.15,
            "mouse_randomness": -0.05,
            "idle_interruption": -0.2
        }

    def start(self):
        bus.subscribe(EnvTopics.APP_CHANGED, self._on_app_changed)
        bus.subscribe(EnvTopics.WINDOW_CHANGED, self._on_window_changed)
        bus.subscribe(EnvTopics.ACTIVITY_CLASSIFIED, self._on_activity)
        bus.subscribe("env.raw.input", self._on_input_metrics)
        self.logger.info("Focus Engine Phase 2 started")

    def stop(self):
        bus.unsubscribe(EnvTopics.APP_CHANGED, self._on_app_changed)
        bus.unsubscribe(EnvTopics.WINDOW_CHANGED, self._on_window_changed)
        bus.unsubscribe(EnvTopics.ACTIVITY_CLASSIFIED, self._on_activity)
        bus.unsubscribe("env.raw.input", self._on_input_metrics)

    def _on_app_changed(self, event: Event):
        self._adjust_focus(self.weights["app_switch"])

    def _on_window_changed(self, event: Event):
        # We'll treat title changes in browsers as tab switches
        app = event.payload.get("app", "")
        if any(b in app for b in ("chrome", "brave", "edge", "firefox")):
            self._adjust_focus(self.weights["tab_switch"])

    def _on_input_metrics(self, event: Event):
        metrics = event.payload
        typing = metrics.get("typing_frequency", 0)
        mouse = metrics.get("mouse_activity", 0)
        
        # Consistent typing (not 0, but not 1.0 which would be key-mashing)
        if 0.1 < typing < 0.8:
            self._adjust_focus(self.weights["typing_consistency"])
        
        # Erratic mouse movement (high activity but low dist per move?)
        if mouse > 0.8:
            self._adjust_focus(self.weights["mouse_randomness"])

    def _on_activity(self, event: Event):
        activity = event.payload.get("name")
        if activity == "coding":
            self._adjust_focus(0.05)
        elif activity == "gaming":
            self._adjust_focus(-0.02)

    def _adjust_focus(self, delta: float):
        self.focus_score = max(0.0, min(1.0, self.focus_score + delta))
        self._derive_cognitive_state()
        self._publish_update()

    def _derive_cognitive_state(self):
        old_state = self.cognitive_state
        
        if self.focus_score > 0.85:
            self.cognitive_state = "deep_work"
        elif self.focus_score > 0.6:
            self.cognitive_state = "focused"
        elif self.focus_score < 0.3:
            self.cognitive_state = "overwhelmed"
        elif self.focus_score < 0.5:
            self.cognitive_state = "distracted"
        else:
            self.cognitive_state = "neutral"
            
        if self.cognitive_state != old_state:
            bus.publish(EnvTopics.COGNITIVE_STATE_CHANGED, {
                "from": old_state, 
                "to": self.cognitive_state,
                "score": self.focus_score
            })

    def _publish_update(self):
        # Recovery over time
        now = time.time()
        dt = now - self.last_update
        if dt > 10: # Every 10 seconds of stability recovers some focus
            self.focus_score = min(1.0, self.focus_score + 0.02)
            self.last_update = now
            
        bus.publish(EnvTopics.FOCUS_SCORE_CHANGED, {
            "score": round(self.focus_score, 2),
            "state": self.cognitive_state
        })
