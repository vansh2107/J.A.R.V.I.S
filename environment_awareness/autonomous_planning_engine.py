import logging
import uuid
from core.event_bus import bus, Event
from .environment_events import EnvTopics
from .environment_models import PlanState

class AutonomousPlanningEngine:
    """Enables multi-step intelligent workspace preparation (Phase 5)."""
    def __init__(self, trust_manager):
        self.logger = logging.getLogger("EnvAwareness.Planning")
        self.trust_manager = trust_manager
        self.active_plans = {}

    def start(self):
        bus.subscribe(EnvTopics.INTENT_PREDICTED, self._on_intent)
        self.logger.info("Autonomous Planning Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.INTENT_PREDICTED, self._on_intent)

    def _on_intent(self, event: Event):
        intent = event.payload.get("intent")
        if intent == "starting_development_session":
            self._create_dev_plan()

    def _create_dev_plan(self):
        plan_id = str(uuid.uuid4())[:8]
        plan = PlanState(
            id=plan_id,
            goal="prepare_dev_workspace",
            steps=[
                {"action": "open_ide", "args": {"project": "recent"}},
                {"action": "restore_terminals", "args": {}},
                {"action": "activate_focus_mode", "args": {}}
            ]
        )
        
        self.active_plans[plan_id] = plan
        bus.publish(EnvTopics.PLAN_CREATED, plan.__dict__)
        self.logger.info(f"Plan Created: {plan.goal} (ID: {plan_id})")
