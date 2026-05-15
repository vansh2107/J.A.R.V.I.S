import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class AttentionProtectionEngine:
    """
    Distraction suppression, intelligent batching, and interruption scoring.
    """
    def __init__(self, state_aggregator):
        self.logger = logging.getLogger("EnvAwareness.AttentionProtection")
        self.state_aggregator = state_aggregator

    def start(self):
        self.logger.info("AttentionProtectionEngine started.")

    def stop(self):
        pass
