import logging
import time
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class EcosystemSyncEngine:
    """Synchronizes cognitive state across devices (Phase 8)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.EcosystemSync")
        self.state_aggregator = state_aggregator
        self.last_sync = 0

    def start(self):
        bus.subscribe(EnvTopics.STATE_UPDATED, self._on_state_update)
        self.logger.info("Ecosystem Sync Engine started (Local-First Mode)")

    def stop(self):
        bus.unsubscribe(EnvTopics.STATE_UPDATED, self._on_state_update)

    def _on_state_update(self, event: Event):
        now = time.time()
        if now - self.last_sync < 5: # Throttled sync
            return
            
        state = self.state_aggregator.get_state()
        # In a real system, this would broadcast to local network or cloud relay
        # self._broadcast_state(state)
        self.last_sync = now
        
        bus.publish(EnvTopics.ECOSYSTEM_SYNC, {
            "devices": ["desktop", "phone"],
            "timestamp": now
        })

    def handle_incoming_sync(self, remote_state):
        """Merges remote state from another device."""
        self.logger.info("Received sync from ecosystem partner")
        # Logic to merge remote presence/intent would go here
