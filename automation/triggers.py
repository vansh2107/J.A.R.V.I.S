import logging
from typing import Dict, Any, List, Optional
from .workflows import WorkflowRegistry, Workflow

logger = logging.getLogger("TriggerEngine")

class TriggerEngine:
    """
    Evaluates incoming events against registered workflow triggers.
    Ensures conditions map accurately before triggering a workflow execution.
    """
    def __init__(self, registry: WorkflowRegistry):
        self.registry = registry

    def evaluate_event(self, event_type: str, payload: Dict[str, Any]) -> List[Workflow]:
        """
        Matches an incoming event to any eligible workflows.
        Returns a list of Workflows that should be triggered.
        """
        matched_workflows = []
        for workflow in self.registry.get_all():
            if not workflow.is_active:
                continue

            for trigger in workflow.triggers:
                if trigger.event_type == event_type:
                    if self._check_conditions(trigger.conditions, payload):
                        matched_workflows.append(workflow)
                        break # Only trigger a workflow once per event
                        
        return matched_workflows

    def _check_conditions(self, conditions: Dict[str, Any], payload: Dict[str, Any]) -> bool:
        """
        Validates that all key-value pairs in `conditions` match the incoming `payload`.
        If conditions are empty, it's considered a universal match.
        """
        if not conditions:
            return True
            
        for key, expected_value in conditions.items():
            actual_value = payload.get(key)
            # Basic equality check. For a production system, this could be expanded
            # to support operators (e.g. >, <, in list).
            if str(actual_value).lower() != str(expected_value).lower():
                return False
                
        return True
