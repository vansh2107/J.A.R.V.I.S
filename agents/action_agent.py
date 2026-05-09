import logging
from typing import Any, Dict
from core.agent import Agent
from modules.executor import ActionExecutor

class ActionAgent(Agent):
    """
    Agent responsible for executing system commands and automation.
    Wraps ActionExecutor.
    """
    
    def __init__(self):
        super().__init__("action")

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        command = task.get("input") or task.get("command")
        action_type = task.get("action")
        
        # If the task comes from the orchestrator with a pre-defined action
        if action_type:
            # Handle specific action types
            pass
            
        # Fallback to manual execution logic
        if command:
            result = ActionExecutor.execute_manual(command)
            if result:
                return {
                    "result": result,
                    "confidence": 1.0,
                    "reasoning": "Executed via ActionExecutor"
                }

        return {"result": None, "confidence": 0.0}

# Singleton instance
action_agent = ActionAgent()
