import logging
from typing import Any, Dict, Optional
from core.agent import Agent
from modules import context_engine

class ContextAgent(Agent):
    """
    Agent responsible for maintaining a real-time world model and system awareness.
    Wraps existing Context Awareness Engine.
    """
    
    def __init__(self):
        super().__init__("context")

    def start(self):
        context_engine.start()
        self.running = True

    def stop(self):
        context_engine.stop()
        self.running = False

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        action = task.get("action")
        
        if action == "get_context":
            snap = context_engine.get_context()
            return {
                "result": snap.to_dict() if snap else None,
                "confidence": 1.0 if snap else 0.0,
                "reasoning": "Real-time snapshot"
            }
        
        elif action == "get_summary":
            summary = context_engine.get_summary()
            return {"result": summary, "confidence": 1.0}
            
        elif action == "resolve_context":
            command = task.get("input")
            if command:
                plan = context_engine.resolve_with_plan(command)
                return {
                    "result": plan,
                    "confidence": plan.get("confidence", 0.0),
                    "reasoning": f"Resolved via {plan.get('source')}"
                }

        return {"result": None, "confidence": 0.0}

# Singleton instance
context_agent = ContextAgent()
