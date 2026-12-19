import logging
from event_bus import bus, Event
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

    # Map the higher-level capability names used by awareness engines onto the
    # concrete sensor keys. Anything unknown defaults to denied (fail-safe).
    _CAPABILITY_SENSOR = {
        "webcam_awareness": "vision",
        "vision": "vision",
        "wearable_health": "vision",   # wearable telemetry gated behind vision/sensor opt-in
        "audio": "audio",
        "location": "location",
    }

    def is_allowed(self, capability):
        """Capability-level permission check used by awareness engines.

        Falls back to denying unknown capabilities so a missing sensor name can
        never silently enable a disabled sensor."""
        sensor = self._CAPABILITY_SENSOR.get(capability, capability)
        return self.check_permission(sensor)

    def emergency_disable(self):
        """Disables all physical sensors instantly."""
        for sensor in self.permissions:
            self.permissions[sensor] = False
        bus.publish(EnvTopics.PRIVACY_BOUNDARY_ALERT, {"action": "emergency_disable"})
        self.logger.critical("EMERGENCY DISABLE TRIGGERED. ALL SENSORS OFFLINE.")
