from typing import Dict, Any
from core.agent import Agent
from core.dialogue_state import dialogue_state
from core.personality import personality
from modules.ai import IntentRouter, ChatManager

class ReasoningAgent(Agent):
    """
    Agent responsible for intent detection, planning, and multi-step reasoning.
    Acts as the primary decision-making layer for the orchestrator.
    Now supports Conversational Continuity and Adaptive Personality.
    """
    
    def __init__(self):
        super().__init__("reasoning")

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        user_input = task.get("input", "").lower()
        system_context = task.get("context", {})
        memory = task.get("memory")
        
        if not user_input:
            return {"result": None, "confidence": 0.0}

        # Analyze mood and adapt personality state
        personality.analyze_mood(user_input, system_context.get("result", {}))

        # Get current dialogue state context and merge with system context
        dialogue_context = dialogue_state.get_dialogue_context()
        dialogue_context["system_context"] = system_context.get("result", {})

        # 1. Direct Vision Triggers (Fast Path)
        vision_keywords = ["what's on screen", "what is on screen", "describe the screen", "read this", "summarize this"]
        if any(kw in user_input for kw in vision_keywords):
            dialogue_state.add_turn(user_input, "analyze_screen")
            return {
                "intent": "analyze_screen",
                "type": "command",
                "actions": [{"agent": "vision", "action": "analyze_screen", "query": user_input}],
                "confidence": 1.0,
                "reasoning": "Direct visual query detected."
            }

        # 2. Intent Routing (With Full Context)
        ai_data = IntentRouter.route(user_input, context=dialogue_context)
        intent = ai_data.get("intent")
        type = ai_data.get("type")
        entities = ai_data.get("entities", {})
        
        # Add turn to dialogue state
        dialogue_state.add_turn(user_input, intent, entities)
        
        actions = []
        
        if type == "command":
            if intent == "analyze_screen":
                actions.append({"agent": "vision", "action": "analyze_screen", "query": user_input})
            elif intent == "click_element" or "click" in user_input:
                actions.append({"agent": "vision", "action": "find_element", "description": user_input})
            elif intent == "open_app":
                actions.append({"agent": "action", "action": "open", "input": user_input})
            elif intent == "play_song":
                actions.append({"agent": "action", "action": "play", "input": user_input})
            elif intent == "media_control":
                actions.append({"agent": "action", "action": "media", "input": user_input})
            elif intent == "translate":
                actions.append({"agent": "action", "action": "translate", "input": user_input})
            else:
                actions.append({"agent": "action", "action": "execute", "input": user_input})
                
        elif type == "query":
            actions.append({"agent": "action", "action": "search", "input": user_input})
            
        elif type == "chat":
            response = ChatManager.generate_ai_response(user_input, context=dialogue_context)
            dialogue_state.update_last_response(response)
            return {
                "result": response,
                "intent": "chat",
                "actions": [{"agent": "voice", "action": "speak", "text": response}],
                "confidence": ai_data.get("confidence", 0.9) / 100.0,
                "reasoning": "Context-aware conversational response"
            }

        return {
            "intent": intent,
            "type": type,
            "actions": actions,
            "confidence": ai_data.get("confidence", 0.0) / 100.0,
            "reasoning": ai_data.get("reasoning", f"AI detected {intent} intent.")
        }

# Singleton instance
reasoning_agent = ReasoningAgent()
