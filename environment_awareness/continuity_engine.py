import logging
import time
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class ContinuityEngine:
    """Tracks project context across system restarts (Phase 4)."""
    def __init__(self, relationship_memory):
        self.logger = logging.getLogger("EnvAwareness.Continuity")
        self.memory = relationship_memory

    def start(self):
        # On startup, check if we need to restore context
        bus.subscribe(EnvTopics.USER_IDLE_STATE, self._check_on_return)
        self.logger.info("Continuity Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.USER_IDLE_STATE, self._check_on_return)

    def _check_on_return(self, event: Event):
        if not event.payload.get("idle"): # Returning from idle
            context = self.memory.get_context_for_restoration()
            if context:
                bus.publish(EnvTopics.CONTINUITY_RESTORED, {
                    "project": context.get("name"),
                    "last_active": context.get("last_active"),
                    "tasks": context.get("tasks_pending", [])
                })
