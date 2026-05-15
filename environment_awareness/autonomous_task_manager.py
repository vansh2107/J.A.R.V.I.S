import logging
import time
import uuid
from core.event_bus import bus, Event
from .environment_events import EnvTopics
from .environment_models import TrustLevel, ActionAudit

class AutonomousTaskManager:
    """Manages background autonomous tasks with permissions (Phase 3)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.AutonomousTasks")
        self.trust_level = TrustLevel.SUGGEST
        self.audit_log = []

    def start(self):
        bus.subscribe(EnvTopics.TRUST_LEVEL_CHANGED, self._on_trust_change)
        bus.subscribe(EnvTopics.SESSION_ENDED, self._on_session_end)
        self.logger.info("Autonomous Task Manager started")

    def stop(self):
        bus.unsubscribe(EnvTopics.TRUST_LEVEL_CHANGED, self._on_trust_change)
        bus.unsubscribe(EnvTopics.SESSION_ENDED, self._on_session_end)

    def _on_trust_change(self, event: Event):
        self.trust_level = event.payload.get("level", TrustLevel.SUGGEST)

    def _on_session_end(self, event: Event):
        # Example: After a long session, suggest a summary
        duration = event.payload.get("duration", 0)
        if duration > 1800: # 30 mins
            self._propose_action(
                action="session_summary",
                message="That was a long session. Should I generate a summary of your activity and missed notifications?",
                risk="low"
            )

    def _propose_action(self, action, message, risk="low"):
        audit = ActionAudit(id=str(uuid.uuid4())[:8], action=action)
        self.audit_log.append(audit)
        
        # Risk-based trust check
        if risk == "low" and self.trust_level >= TrustLevel.AUTONOMOUS:
            self._execute_action(audit)
        else:
            bus.publish(EnvTopics.AUTONOMOUS_ACTION_SUGGESTED, {
                "id": audit.id,
                "type": "task",
                "action": action,
                "message": message,
                "trust_needed": TrustLevel.CONFIRM if risk == "high" else TrustLevel.SUGGEST
            })

    def _execute_action(self, audit):
        audit.status = "executed"
        bus.publish(EnvTopics.AUTONOMOUS_ACTION_EXECUTED, audit.__dict__)
        self.logger.info(self._format_audit_log(audit))

    def _format_audit_log(self, audit):
        return f"Autonomous Action Executed: {audit.action} (ID: {audit.id})"
