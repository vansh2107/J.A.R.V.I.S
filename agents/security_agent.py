import logging
from typing import Any, Dict
from core.agent import Agent

class SecurityAgent(Agent):
    """
    Agent responsible for safety, permissions, and command validation.
    Acts as a gatekeeper for destructive actions.
    """
    
    def __init__(self):
        super().__init__("security")
        self.restricted_commands = ["format", "rm -rf", "del /s", "shutdown", "restart"]

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def validate_command(self, command: str) -> bool:
        """Checks if a command is safe to execute."""
        cmd_lower = command.lower()
        for restricted in self.restricted_commands:
            if restricted in cmd_lower:
                logging.warning(f"Security Agent: Destructive command blocked: {command}")
                return False
        return True

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        action = task.get("action")
        command = task.get("input")
        
        if action == "validate" and command:
            is_safe = self.validate_command(command)
            return {
                "result": is_safe,
                "confidence": 1.0,
                "reasoning": "Checked against restricted command list."
            }

        return {"result": True, "confidence": 1.0}

# Singleton instance
security_agent = SecurityAgent()
