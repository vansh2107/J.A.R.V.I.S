import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class SmartDeviceCoordinator:
    """
    Coordinates smart lights, speakers, and IoT devices to match cognitive states.
    """
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.SmartDevices")

    def start(self):
        bus.subscribe(EnvTopics.ROOM_MODE_CHANGED, self._on_room_mode_change)
        self.logger.info("SmartDeviceCoordinator started.")

    def stop(self):
        bus.unsubscribe(EnvTopics.ROOM_MODE_CHANGED, self._on_room_mode_change)

    def _on_room_mode_change(self, event: Event):
        mode = event.payload.get("mode")
        self.logger.info(f"Coordinating IoT devices for room mode: {mode}")
