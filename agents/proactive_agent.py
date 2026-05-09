import logging
import time
import threading
from typing import Any, Dict, List
from core.agent import Agent
from core.event_bus import bus
from modules.behavior import BehaviorTracker

class ProactiveAgent(Agent):
    """
    Agent responsible for anticipating user needs and providing recommendations.
    """
    
    def __init__(self):
        super().__init__("proactive")

    def start(self):
        self.running = True
        bus.subscribe("app_opened", self._on_app_opened)

    def stop(self):
        self.running = False

    def _on_app_opened(self, data: Dict[str, Any]):
        """Triggered when an app is opened to suggest companions."""
        app = data.get("app")
        if not app: return
        
        # Give the user a moment
        time.sleep(2)
        
        # Ambient Intelligence: Defer suggestions during deep work
        from core.ambient import ambient
        if not ambient.can_interrupt(urgency="low"):
            logging.info(f"Proactive Agent: Deferring suggestions for {app} due to ambient state.")
            return

        recs = BehaviorTracker.get_recommendations({"last_app": app})
        for rec in recs:
            bus.publish("suggestion_ready", rec)

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        action = task.get("action")
        
        if action == "get_suggestions":
            context = task.get("context", {})
            recs = BehaviorTracker.get_recommendations(context)
            return {"result": recs, "confidence": 0.8}

        return {"result": None, "confidence": 0.0}

# Singleton instance
proactive_agent = ProactiveAgent()
