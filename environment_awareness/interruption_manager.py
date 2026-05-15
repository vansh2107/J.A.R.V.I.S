import logging
import time
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class InterruptionManager:
    """Intelligently decides when and how to interrupt the user (Phase 3)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.Interruption")
        self.state_aggregator = state_aggregator
        self.pending_notifications = []

    def start(self):
        bus.subscribe(EnvTopics.AUTONOMOUS_ACTION_SUGGESTED, self._on_suggestion)
        bus.subscribe(EnvTopics.COGNITIVE_STATE_CHANGED, self._on_focus_change)
        self.logger.info("Interruption Manager started")

    def stop(self):
        bus.unsubscribe(EnvTopics.AUTONOMOUS_ACTION_SUGGESTED, self._on_suggestion)
        bus.unsubscribe(EnvTopics.COGNITIVE_STATE_CHANGED, self._on_focus_change)

    def _on_suggestion(self, event: Event):
        state = self.state_aggregator.get_state()
        
        # Priority Logic
        if state.cognitive_state == "deep_work":
            self.logger.info("Suppressing interruption due to Deep Work. Queueing...")
            self.pending_notifications.append(event.payload)
        else:
            self._deliver(event.payload)

    def _on_focus_change(self, event: Event):
        new_state = event.payload.get("to")
        if new_state != "deep_work" and self.pending_notifications:
            self.logger.info("Exited Deep Work. Flushing notification queue.")
            while self.pending_notifications:
                notif = self.pending_notifications.pop(0)
                self._deliver(notif)

    def _deliver(self, payload):
        # Determine mode based on payload and current state
        # In Phase 3, we prefer HUD for everything unless it's critical
        bus.publish(EnvTopics.ADAPTIVE_RESPONSE_SUGGESTED, {
            "text": payload.get("message"),
            "mode": "hud" # Default to HUD in Phase 3
        })
