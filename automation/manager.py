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

        # Workflows halted at the confirmation gate, awaiting a human "yes"/"no".
        # Keyed by workflow id; value is the Workflow object. Populated in
        # _orchestrate_workflow and consumed by confirm_workflow / dismiss_workflow.
        self.pending_confirmations: Dict[str, Any] = {}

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
                # Queue it so a human "yes"/"no" can resolve it (see
                # confirm_workflow / dismiss_workflow).
                self.pending_confirmations[workflow.id] = workflow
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

    # ── Human confirmation channel ────────────────────────────────────────────
    # The confirmation gate halts workflows that require a human "yes". These
    # methods let jarvis.py resolve a pending confirmation on the user's behalf.

    def list_pending(self) -> list:
        """Workflows currently awaiting confirmation (name + description)."""
        return [
            {"id": w.id, "name": w.name, "description": w.description}
            for w in self.pending_confirmations.values()
        ]

    def confirm_workflow(self, workflow_id: str) -> tuple:
        """Execute a workflow the user just confirmed.

        Returns (ok, message). Unknown/expired ids return (False, reason) so the
        caller can speak an honest error instead of pretending it ran.
        """
        workflow = self.pending_confirmations.pop(workflow_id, None)
        if workflow is None:
            return False, f"I have no pending confirmation for '{workflow_id}'."

        # Re-check eligibility: the cooldown may have elapsed or the workflow
        # may no longer be appropriate since it was queued.
        is_eligible, reason = self.planner.plan_execution(workflow)
        if not is_eligible:
            return False, f"'{workflow.name}' can't run right now ({reason})."

        with self._execution_lock:
            self.planner.mark_started(workflow)
            bus.publish(Event(
                event_type="automation_triggered",
                payload={"workflow_id": workflow.id, "name": workflow.name},
                priority=EventPriority.HIGH,
                source_agent="automation_engine"
            ))
            success, trace = self.executor.execute_workflow(workflow)
            self.planner.mark_completed(workflow, success, trace)

        if success:
            return True, f"Running '{workflow.name}', Boss."
        return False, f"'{workflow.name}' was confirmed but failed to complete."

    def dismiss_workflow(self, workflow_id: str) -> tuple:
        """Drop a pending confirmation without running. Returns (ok, message)."""
        workflow = self.pending_confirmations.pop(workflow_id, None)
        if workflow is None:
            return False, f"I have no pending confirmation for '{workflow_id}'."
        return True, f"Alright, skipping '{workflow.name}'."
