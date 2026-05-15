import logging
import time
from core.event_bus import bus, Event
from .environment_events import EnvTopics
from .environment_models import TrustLevel

class WorkspacePreparationEngine:
    """Prepares the desktop environment for predicted workflows (Phase 3)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.WorkspacePrep")
        self.last_prep_time = 0
        self.PREP_COOLDOWN = 600 # 10 minutes

    def start(self):
        bus.subscribe(EnvTopics.INTENT_PREDICTED, self._on_intent)
        self.logger.info("Workspace Preparation Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.INTENT_PREDICTED, self._on_intent)

    def _on_intent(self, event: Event):
        intent = event.payload.get("intent")
        confidence = event.payload.get("confidence", 0)
        
        if confidence < 0.8 or (time.time() - self.last_prep_time < self.PREP_COOLDOWN):
            return

        if intent == "starting_development_session":
            self._suggest_prep("Would you like me to restore your recent project context and documentation?")
        elif intent == "code_review":
            self._suggest_prep("Shall I prepare the PR checklist and open relevant source files?")

    def _suggest_prep(self, message):
        # In Phase 3, we suggest via the Autonomous Action topic
        bus.publish(EnvTopics.AUTONOMOUS_ACTION_SUGGESTED, {
            "type": "workspace_prep",
            "message": message,
            "priority": "medium",
            "trust_needed": TrustLevel.SUGGEST
        })
        self.last_prep_time = time.time()
