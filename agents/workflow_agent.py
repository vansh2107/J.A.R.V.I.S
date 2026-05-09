import logging
import time
from typing import Any, Dict, List
from core.agent import Agent
from core.event_bus import bus
from modules.routine import RoutineEngine

class WorkflowAgent(Agent):
    """
    Agent responsible for managing complex workflows, routines, and session state.
    """
    
    def __init__(self):
        super().__init__("workflow")
        self.routine_engine = RoutineEngine()

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def execute_routine(self, name: str):
        routine = self.routine_engine.get(name)
        if not routine:
            logging.warning(f"Workflow Agent: Routine '{name}' not found.")
            return False
            
        steps = routine.get("steps", [])
        logging.info(f"Workflow Agent: Executing routine '{name}' ({len(steps)} steps)")
        
        for step in steps:
            cmd = step.get("cmd")
            delay = step.get("delay", 0.5)
            if cmd:
                # Publish to bus so orchestrator picks it up
                bus.publish("task_requested", {"input": cmd, "source": f"routine:{name}"})
                if delay > 0:
                    time.sleep(delay)
        return True

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        action = task.get("action")
        name = task.get("name")
        
        if action == "execute_routine" and name:
            success = self.execute_routine(name)
            return {"result": "started" if success else "failed", "confidence": 1.0}
            
        elif action == "list_routines":
            return {"result": self.routine_engine.list_all(), "confidence": 1.0}

        return {"result": None, "confidence": 0.0}

# Singleton instance
workflow_agent = WorkflowAgent()
