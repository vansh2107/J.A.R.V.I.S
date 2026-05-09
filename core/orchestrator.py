import logging
import uuid
from typing import Any, Dict, List, Optional
from core.dialogue_state import dialogue_state
from core.personality import personality
from core.event_bus import bus, EventPriority
from core.agent import Agent
from core.multimodal import multimodal_resolver, interaction_planner

class Orchestrator:
    """The central brain that coordinates specialized agents."""
    
    def __init__(self):
        self.agents: Dict[str, Agent] = {}
        self.running = False
        self._register_default_agents()

    def _register_default_agents(self):
        """Initializes and registers all core agents."""
        try:
            from agents.voice_agent import voice_agent
            from agents.vision_agent import vision_agent
            from agents.context_agent import context_agent
            from agents.memory_agent import memory_agent
            from agents.action_agent import action_agent
            from agents.workflow_agent import workflow_agent
            from agents.notification_agent import notification_agent
            from agents.proactive_agent import proactive_agent
            from agents.reasoning_agent import reasoning_agent
            from agents.security_agent import security_agent
            from agents.search_agent import search_agent

            self.register_agent(voice_agent)
            self.register_agent(vision_agent)
            self.register_agent(context_agent)
            self.register_agent(memory_agent)
            self.register_agent(action_agent)
            self.register_agent(workflow_agent)
            self.register_agent(notification_agent)
            self.register_agent(proactive_agent)
            self.register_agent(reasoning_agent)
            self.register_agent(security_agent)
            self.register_agent(search_agent)
        except ImportError as e:
            logging.error(f"Orchestrator: Failed to import agents: {e}")

    def register_agent(self, agent: Agent):
        """Register a new specialized agent."""
        self.agents[agent.name] = agent

    def start(self):
        """Start the orchestrator and all registered agents."""
        self.running = True
        for agent in self.agents.values():
            try:
                agent.start()
            except Exception as e:
                logging.error(f"Orchestrator: Failed to start agent '{agent.name}': {e}")

    def stop(self):
        """Stop the orchestrator and all registered agents."""
        self.running = False
        for agent in self.agents.values():
            agent.stop()
        logging.info("Orchestrator: System offline.")

    def route_task(self, user_input: str, correlation_id: str = None) -> Dict[str, Any]:
        """
        Main entry point for user requests.
        Coordinates multiple agents with real-time event tracking and correlation.
        """
        if not correlation_id:
            correlation_id = str(uuid.uuid4())

        logging.info(f"Orchestrator: Routing task '{user_input}' [CID: {correlation_id}]")
        
        # Publish UserCommandReceived
        bus.publish("UserCommandReceived", {"input": user_input}, source="orchestrator", correlation_id=correlation_id)
        
        # Handle simple interruptions directly
        if user_input.lower() in ["wait", "pause", "stop", "hold on"]:
            active_task = dialogue_state.get_active_task()
            if active_task:
                active_task.status = "paused"
                msg = f"Task '{active_task.intent}' paused. What should I do instead?"
                bus.publish("TaskInterrupted", {"intent": active_task.intent}, source="orchestrator", correlation_id=correlation_id)
                return {"status": "paused", "message": msg}

        results = {}
        
        # 1. Gather Context & Memory
        if "context" in self.agents:
            results["context"] = self.agents["context"].handle_task({"action": "get_context", "input": user_input})
            
        if "memory" in self.agents:
            results["memory"] = self.agents["memory"].handle_task({"action": "recall", "input": user_input})

        # 2. Reasoning / Planning
        if "reasoning" in self.agents:
            plan = self.agents["reasoning"].handle_task({
                "input": user_input,
                "context": results.get("context"),
                "memory": results.get("memory")
            })
            results["plan"] = plan
        else:
            plan = {"intent": "unknown", "actions": [], "confidence": 0}

        # 3. Confidence Check
        confidence = plan.get("confidence", 0)
        if confidence < 0.3:
            personality.update_from_failure()
            msg = "I'm not sure what you mean. Could you clarify?"
            bus.publish("ActionFailed", {"reason": "low_confidence", "input": user_input}, source="orchestrator", correlation_id=correlation_id)
            return {"status": "clarification_needed", "message": msg}

        # 4. Multimodal Resolution (Visual Grounding)
        if multimodal_resolver.is_multimodal(user_input):
            grounding = multimodal_resolver.resolve_reference(user_input, results.get("context", {}))
            if grounding.get("confidence", 0) > 0.7:
                bus.publish("VisualReferenceResolved", grounding, source="orchestrator", correlation_id=correlation_id)
                
                # If it's a direct interaction like "click this"
                if plan.get("intent") in ["click", "use", "interact", "chat"]:
                    action_plan = interaction_planner.plan_action(plan.get("intent", "click"), grounding)
                    if action_plan:
                        plan["actions"] = [action_plan]
                        plan["intent"] = "multimodal_interaction"

        # 5. Task Management
        intent = plan.get("intent")
        if intent and intent != "chat":
            dialogue_state.push_task(intent, plan.get("entities", {}))
            bus.publish("IntentStarted", {"intent": intent}, source="orchestrator", correlation_id=correlation_id)

        # 5. Execution
        final_output = []
        for action in plan.get("actions", []):
            agent_name = action.get("agent")
            if agent_name in self.agents:
                # Operational Awareness: Track individual action start
                bus.publish("ActionStarted", {"agent": agent_name, "action": action.get("action")}, 
                            source="orchestrator", correlation_id=correlation_id)
                
                # Inject correlation ID into task
                action["correlation_id"] = correlation_id
                action_result = self.agents[agent_name].handle_task(action)
                
                # Operational Awareness: Track individual action completion
                bus.publish("ActionCompleted", {"agent": agent_name, "result": action_result}, 
                            source="orchestrator", correlation_id=correlation_id)
                
                final_output.append(action_result)

        # 6. Task Completion
        if intent and intent != "chat":
            dialogue_state.pop_task()
            bus.publish("IntentCompleted", {"intent": intent}, source="orchestrator", correlation_id=correlation_id)

        # 7. Resume Paused Tasks if any
        resumed_msg = ""
        active_task = dialogue_state.get_active_task()
        if active_task and active_task.status == "paused":
            active_task.status = "active"
            resumed_msg = f"\nResuming previous task: {active_task.intent}"
            bus.publish("TaskResumed", {"intent": active_task.intent}, source="orchestrator", correlation_id=correlation_id)

        # 8. Feedback
        response = plan.get("result", "")
        if response:
            dialogue_state.update_last_response(response)

        return {
            "status": "success",
            "data": results,
            "actions": final_output,
            "message": response + resumed_msg,
            "correlation_id": correlation_id
        }

    def _resolve_conflicts(self, agent_data: Dict[str, Any], action_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Handle conflicting agent outputs based on confidence scores."""
        return {
            "status": "success",
            "data": agent_data,
            "actions": action_results
        }

    def dispatch_event(self, event_type: str, payload: Any = None, 
                       priority: str = "MEDIUM", correlation_id: str = None):
        """Manually trigger a structured event on the shared bus."""
        p = EventPriority[priority.upper()] if isinstance(priority, str) else priority
        bus.publish(event_type, payload, priority=p, source="orchestrator", correlation_id=correlation_id)

# Global singleton
orchestrator = Orchestrator()
