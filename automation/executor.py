import logging
import time
from typing import List, Dict, Any, Tuple
from .workflows import Workflow, ActionStep
from core.event_bus import bus, Event, EventPriority

logger = logging.getLogger("ExecutionEngine")

class ExecutionEngine:
    """
    Executes an action plan step-by-step.
    Handles partial failures, sequential execution, and timeout reporting.
    """
    def execute_workflow(self, workflow: Workflow) -> Tuple[bool, List[Dict[str, Any]]]:
        """
        Runs a workflow sequentially. 
        Returns a boolean indicating total success, and a trace of all executed steps.
        """
        execution_trace = []
        overall_success = True
        
        for step in workflow.steps:
            success, message = self._execute_step(step)
            
            trace_entry = {
                "step_name": step.name,
                "action_type": step.action_type,
                "success": success,
                "message": message
            }
            execution_trace.append(trace_entry)
            
            bus.publish(Event(
                event_type="action_executed" if success else "action_failed",
                payload=trace_entry,
                priority=EventPriority.MEDIUM,
                source_agent="automation_engine"
            ))

            if not success:
                logger.warning(f"Automation Step Failed: {step.name} - {message}")
                if not step.optional:
                    overall_success = False
                    logger.error(f"Halting workflow '{workflow.name}' due to strict dependency failure.")
                    break # Abort workflow
                else:
                    logger.info(f"Step '{step.name}' was optional. Continuing workflow.")
                    
            time.sleep(0.5) # Brief delay between automated steps to prevent system spam

        return overall_success, execution_trace

    def _execute_step(self, step: ActionStep) -> Tuple[bool, str]:
        """
        Dispatches the individual step action.
        Integrates with the JARVIS subsystem for actual execution.
        """
        try:
            if step.action_type == "system_command":
                cmd = step.payload.get("command")
                if not cmd:
                    return False, "No command specified"
                    
                # We emit a synthetic event that the central JARVIS listener or ActionExecutor handles
                bus.publish(Event(
                    event_type="execute_system_command",
                    payload={"command": cmd},
                    priority=EventPriority.HIGH,
                    source_agent="automation_engine"
                ))
                return True, f"Dispatched command: {cmd}"
                
            elif step.action_type == "state_change":
                # Used for modifying internal states (e.g. pausing notifications)
                state_key = step.payload.get("state")
                bus.publish(Event(
                    event_type="update_internal_state",
                    payload={"state": state_key},
                    priority=EventPriority.HIGH,
                    source_agent="automation_engine"
                ))
                return True, f"Requested state change: {state_key}"
                
            elif step.action_type == "jarvis_say":
                # Triggers voice feedback proactively
                text = step.payload.get("text")
                bus.publish(Event(
                    event_type="request_speech",
                    payload={"text": text},
                    priority=EventPriority.HIGH,
                    source_agent="automation_engine"
                ))
                return True, "Speech dispatched"
                
            else:
                return False, f"Unknown action_type: {step.action_type}"
                
        except Exception as e:
            return False, f"Execution exception: {str(e)}"
