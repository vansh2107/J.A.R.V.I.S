import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class PhysicalPresenceEngine:
    """Fuses multi-sensor signals into precise human states (Phase 6)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.PhysicalPresence")
        self.state_aggregator = state_aggregator

    def start(self):
        bus.subscribe(EnvTopics.AMBIENT_CONDITIONS_CHANGED, self._on_ambient_change)
        bus.subscribe(EnvTopics.SPATIAL_CONTEXT_UPDATED, self._on_spatial_change)
        self.logger.info("Physical Presence Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.AMBIENT_CONDITIONS_CHANGED, self._on_ambient_change)
        bus.unsubscribe(EnvTopics.SPATIAL_CONTEXT_UPDATED, self._on_spatial_change)

    def _on_ambient_change(self, event: Event):
        room_state = event.payload.get("room_state")
        if room_state == "conversational":
            self._update_presence("in_conversation")

    def _on_spatial_change(self, event: Event):
        location = event.payload.get("location")
        if location == "workstation":
            self._update_presence("at_desk")
        elif location == "outside_room":
            self._update_presence("away")

    def _update_presence(self, state):
        bus.publish(EnvTopics.PHYSICAL_PRESENCE_CHANGED, {"state": state})
