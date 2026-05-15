import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics
from .environment_models import TrustLevel, TrustScore

class TrustAndSafetyManager:
    """Governs autonomous permissions and trust (Phase 5)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.TrustManager")
        self.score = TrustScore()

    def start(self):
        bus.subscribe(EnvTopics.AUTONOMOUS_ACTION_EXECUTED, self._on_action_success)
        self.logger.info("Trust and Safety Manager started")

    def stop(self):
        bus.unsubscribe(EnvTopics.AUTONOMOUS_ACTION_EXECUTED, self._on_action_success)

    def _on_action_success(self, event: Event):
        self.score.successful_actions += 1
        if self.score.successful_actions % 10 == 0:
            self._evolve_trust()

    def _evolve_trust(self):
        if self.score.level < TrustLevel.AUTONOMOUS:
            self.score.level += 1
            bus.publish(EnvTopics.TRUST_LEVEL_CHANGED, {"level": self.score.level})
            self.logger.info(f"Trust Level evolved to {self.score.level}")

    def is_action_allowed(self, risk_level, needed_trust):
        """Checks if an action is safe to perform."""
        return self.score.level >= needed_trust
