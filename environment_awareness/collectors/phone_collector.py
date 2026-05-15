import logging
from core.event_bus import bus
from environment_awareness.environment_events import EnvTopics

logger = logging.getLogger("EnvironmentAwareness.Collectors.Phone")

class PhoneCollector:
    """
    Hooks into FRIDAY subsystem events to detect phone activity.
    """
    def __init__(self):
        self._running = False

    def start(self):
        if self._running:
            return
        self._running = True
        # Subscribe to FRIDAY events (assuming FRIDAY emits these)
        bus.subscribe("friday_notification", self._on_friday_activity)
        bus.subscribe("friday_ping", self._on_friday_activity)
        logger.info("Phone Collector started.")

    def stop(self):
        self._running = False
        bus.unsubscribe("friday_notification", self._on_friday_activity)
        bus.unsubscribe("friday_ping", self._on_friday_activity)
        logger.info("Phone Collector stopped.")

    def _on_friday_activity(self, event):
        bus.publish("phone_activity_detected", payload={})
