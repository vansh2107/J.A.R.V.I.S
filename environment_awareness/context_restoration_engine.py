import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class ContextRestorationEngine:
    """
    When returning to work: restores previous sessions, reopens tabs,
    recovers unfinished workflows, and provides continuity summaries.
    """
    def __init__(self, continuity_engine):
        self.logger = logging.getLogger("EnvAwareness.ContextRestoration")
        self.continuity_engine = continuity_engine

    def start(self):
        bus.subscribe(EnvTopics.SESSION_STARTED, self._on_session_start)
        self.logger.info("ContextRestorationEngine started.")

    def stop(self):
        bus.unsubscribe(EnvTopics.SESSION_STARTED, self._on_session_start)

    def _on_session_start(self, event: Event):
        self.logger.info("Session started. Attempting context restoration from previous session.")
