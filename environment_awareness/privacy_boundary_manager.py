import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class PrivacyBoundaryManager:
    """Manages sensor permissions and provides a central 'kill switch' (Phase 6)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.PrivacyBoundary")
        self.permissions = {
            "audio": True,
            "vision": False, # Disabled by default
            "location": True
        }

    def start(self):
        self.logger.info("Privacy Boundary Manager started")
        if self.permissions["vision"]:
            self.logger.warning("VISION SENSOR ENABLED. Visible indicator required.")

    def stop(self):
        pass

    def check_permission(self, sensor):
        return self.permissions.get(sensor, False)

    def emergency_disable(self):
        """Disables all physical sensors instantly."""
        for sensor in self.permissions:
            self.permissions[sensor] = False
        bus.publish(EnvTopics.PRIVACY_BOUNDARY_ALERT, {"action": "emergency_disable"})
        self.logger.critical("EMERGENCY DISABLE TRIGGERED. ALL SENSORS OFFLINE.")
