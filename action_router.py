import logging
from typing import Dict, Any, Callable
from event_bus import bus as event_bus
from state_manager import state_manager

logger = logging.getLogger("JARVIS.ActionRouter")

class ActionRouter:
    """
    Centralized execution router.
    Routes parsed intents from the Cognition layer to the Execution layer.
    """
    def __init__(self):
        self.routes: Dict[str, Callable] = {}
        # Subscribe to intent detection events
        event_bus.subscribe("INTENT_DETECTED", self.handle_intent)

    def register_route(self, intent_name: str, handler: Callable[[Dict[str, Any]], None]):
        self.routes[intent_name] = handler
        logger.debug(f"Registered route for intent: {intent_name}")

    def handle_intent(self, event) -> None:
        payload = getattr(event, "payload", event)
        intent = payload.get("intent")
        context = payload.get("context", {})
        if not intent: return
            
        handler = self.routes.get(intent)
        if handler:
            try:
                handler(context)
                event_bus.publish("ACTION_EXECUTED", {"intent": intent, "context": context, "status": "success"})
            except Exception as e:
                logger.error(f"Error executing route for {intent}: {e}")
                event_bus.publish("ACTION_EXECUTED", {"intent": intent, "context": context, "status": "failed", "error": str(e)})

action_router = ActionRouter()
