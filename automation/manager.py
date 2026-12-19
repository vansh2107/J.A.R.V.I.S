import logging
import threading
from typing import Dict, Any

from event_bus import bus, Event, EventPriority
from .workflows import WorkflowRegistry
from .triggers import TriggerEngine
from .planner import ActionPlanner
from .executor import ExecutionEngine

logger = logging.getLogger("AutomationManager")

class AutomationManager:
    """
    Central Orchestrator for Proactive Automation.
    Listens to ecosystem events, matches them to workflows, checks safety protocols, and executes.
    """
    def __init__(self):
        self.registry = WorkflowRegistry()
        self.trigger_engine = TriggerEngine(self.registry)
        self.planner = ActionPlanner()
        self.executor = ExecutionEngine()
        
        # We process executions in a separate thread so we never block the event bus
        self._execution_lock = threading.Lock()
        
        self._subscribe_events()

    def _subscribe_events(self):
        """Hook into the universal event bus to monitor triggers."""
        bus.subscribe("*", self._on_any_event)

    def _on_any_event(self, event: Event):
        """
        Universal event listener. Passes the event to the TriggerEngine.
        If a workflow matches, it attempts to execute it.
        """
        # Prevent self-triggering loops (automations triggering automations endlessly)
        if event.source_agent == "automation_engine":
            return
            
        matched_workflows = self.trigger_engine.evaluate_event(event.event_type, event.payload)
        
        for workflow in matched_workflows:
            # We spin up a thread for each matched workflow to handle it asynchronously
            threading.Thread(
                target=self._orchestrate_workflow,
                args=(workflow,),
                daemon=True,
                name=f"AutomationThread-{workflow.id}"
            ).start()

    def _orchestrate_workflow(self, workflow):
        """Handles the lifecycle of a triggered workflow from planning to execution."""
        
        # 1. Planning phase (Checks cooldowns and active states)
        is_eligible, reason = self.planner.plan_execution(workflow)
        if not is_eligible:
            return

        # Acquire execution lock to prevent parallel mass-automations from colliding
        with self._execution_lock:
            # Re-check cooldown inside lock to prevent race conditions
            is_eligible, reason = self.planner.plan_execution(workflow)
            if not is_eligible:
                return
                
            # 2. Confirmation phase
            if workflow.requires_confirmation:
                # Emit a confirmation request event. Execution is halted until a
                # human confirms; no interactive confirmation channel exists yet,
                # so we must NOT auto-run workflows that require confirmation.
                logger.info(f"Workflow '{workflow.id}' requires manual confirmation - pending.")
                # Record the trigger so the workflow cooldown applies. Without
                # this, a workflow that always halts here never records a
                # timestamp and re-prompts on every matching event forever.
                self.planner.mark_triggered(workflow)
                bus.publish(Event(
                    event_type="automation_confirmation_requested",
                    payload={"workflow_id": workflow.id, "name": workflow.name, "description": workflow.description},
                    priority=EventPriority.HIGH,
                    source_agent="automation_engine"
                ))
                try:
                    print(f"[AUTOMATION] Workflow '{workflow.name}' wants to run: "
                          f"{workflow.description}. It requires manual confirmation and was not executed.")
                except Exception:
                    pass
                return

            logger.info(f"Triggering proactive automation: {workflow.name}")
            self.planner.mark_started(workflow)
            
            # Emit UI notification
            bus.publish(Event(
                event_type="automation_triggered",
                payload={"workflow_id": workflow.id, "name": workflow.name},
                priority=EventPriority.HIGH,
                source_agent="automation_engine"
            ))

            # 3. Execution Phase
            success, trace = self.executor.execute_workflow(workflow)
            
            # 4. Finalization
            self.planner.mark_completed(workflow, success, trace)
