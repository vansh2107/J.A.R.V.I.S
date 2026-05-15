import logging
import time
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class AttentionManagementEngine:
    """Detects attention fragmentation and recommends breaks (Phase 4)."""
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.Attention")
        self.state_aggregator = state_aggregator
        self.switch_window = [] # Timestamps of switches
        self.fragmentation_threshold = 5 # switches per minute

    def start(self):
        bus.subscribe(EnvTopics.APP_CHANGED, self._on_switch)
        bus.subscribe(EnvTopics.BROWSER_DOMAIN_CHANGED, self._on_switch)
        self.logger.info("Attention Management Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.APP_CHANGED, self._on_switch)
        bus.unsubscribe(EnvTopics.BROWSER_DOMAIN_CHANGED, self._on_switch)

    def _on_switch(self, event: Event):
        now = time.time()
        self.switch_window.append(now)
        # Keep only last minute
        self.switch_window = [t for t in self.switch_window if now - t < 60]
        
        if len(self.switch_window) > self.fragmentation_threshold:
            bus.publish(EnvTopics.ATTENTION_FRAGMENTED, {
                "rate": len(self.switch_window),
                "threshold": self.fragmentation_threshold
            })
            self._suggest_break()

    def _suggest_break(self):
        # Only suggest once per 30 mins
        pass
