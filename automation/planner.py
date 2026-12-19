import time
import logging
from typing import Dict, Any, List, Tuple
from .workflows import Workflow, ActionStep
from event_bus import bus, Event, EventPriority

logger = logging.getLogger("ExecutionPlanner")

class ActionPlanner:
    """
    Validates and orchestrates the execution of multi-step workflows.
    Generates execution traces and handles safety locks.
    """
    def __init__(self):
        # Maps workflow_id to last execution time for cooldown logic
        self.last_executed: Dict[str, float] = {}

    def plan_execution(self, workflow: Workflow) -> Tuple[bool, str]:
        """
        Validates if a workflow is eligible to run (cooldown checks).
        Returns (is_eligible, reason)
        """
        now = time.time()
        last_time = self.last_executed.get(workflow.id, 0.0)
        
        # Check cooldown
        if (now - last_time) < workflow.cooldown_seconds:
            remaining = int(workflow.cooldown_seconds - (now - last_time))
            logger.debug(f"Workflow '{workflow.id}' blocked by cooldown. ({remaining}s remaining)")
            return False, f"Cooldown active for {remaining}s"
            
        return True, "Eligible"

    def mark_started(self, workflow: Workflow):
        """Records execution time for cooldown tracking."""
        self.last_executed[workflow.id] = time.time()

        bus.publish(Event(
            event_type="workflow_started",
            payload={"workflow_id": workflow.id, "name": workflow.name},
            priority=EventPriority.HIGH,
            source_agent="automation_engine"
        ))

    def mark_triggered(self, workflow: Workflow):
        """
        Records the trigger time WITHOUT emitting a workflow_started event.

        Used when a workflow is matched and halted at the confirmation gate
        (or otherwise declines to run). The cooldown must still apply, or a
        workflow that always halts would re-prompt on every matching event —
        the trigger repeats forever because nothing ever recorded a timestamp.
        """
        self.last_executed[workflow.id] = time.time()

    def mark_completed(self, workflow: Workflow, success: bool, results: List[Dict[str, Any]]):
        """Emits completion events and execution traces."""
        bus.publish(Event(
            event_type="workflow_completed" if success else "workflow_failed",
            payload={
                "workflow_id": workflow.id,
                "name": workflow.name,
                "execution_trace": results
            },
            priority=EventPriority.HIGH,
            source_agent="automation_engine"
        ))
        
        if success:
            logger.info(f"Workflow '{workflow.id}' completed successfully.")
        else:
            logger.error(f"Workflow '{workflow.id}' failed during execution.")
