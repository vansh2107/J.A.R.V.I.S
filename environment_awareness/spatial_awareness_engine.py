import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class SpatialAwarenessEngine:
    """Infers user's physical location relative to workstation (Phase 6)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.Spatial")
        self.state_aggregator = state_aggregator

    def start(self):
        bus.subscribe(EnvTopics.USER_IDLE_STATE, self._on_idle_change)
        bus.subscribe(EnvTopics.PRESENCE_CHANGED, self._on_presence_change)
        self.logger.info("Spatial Awareness Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.USER_IDLE_STATE, self._on_idle_change)
        bus.unsubscribe(EnvTopics.PRESENCE_CHANGED, self._on_presence_change)

    def _on_idle_change(self, event: Event):
        idle = event.payload.get("idle")
        if not idle:
            bus.publish(EnvTopics.SPATIAL_CONTEXT_UPDATED, {"location": "workstation"})

    def _on_presence_change(self, event: Event):
        # Merge with mobile proximity signals (future)
        presence = event.payload.get("to")
        if presence == "away":
            bus.publish(EnvTopics.SPATIAL_CONTEXT_UPDATED, {"location": "outside_room"})
        elif presence == "on_phone":
            bus.publish(EnvTopics.SPATIAL_CONTEXT_UPDATED, {"location": "mobile_active"})
