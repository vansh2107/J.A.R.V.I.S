import logging
from typing import Any, Dict, List, Optional
from core.agent import Agent
from modules import persistent_memory
import json
import os
from datetime import datetime

class MemoryAgent(Agent):
    """
    Agent responsible for persistent memory, session recall, and preference storage.
    Wraps existing JarvisMemory (active memory) and PersistentMemoryEngine (long-term memory).
    """
    
    def __init__(self):
        super().__init__("memory")
        self.memory_file = "logs/memory.json"
        self.data = {}
        self.load_memory()

    def start(self):
        self.running = True

    def stop(self):
        self.save_memory()
        self.running = False

    def load_memory(self):
        """Loads active memory from JSON file."""
        try:
            if os.path.exists(self.memory_file):
                with open(self.memory_file, 'r') as f:
                    self.data = json.load(f)
            else:
                self.data = {
                    "last_command": "",
                    "last_app": "",
                    "daily_requests": 0,
                    "daily_tokens": 0,
                    "last_reset_date": datetime.now().strftime("%Y-%m-%d"),
                    "tasks": []
                }
                self.save_memory()
        except Exception as e:
            logging.error(f"Memory Agent: Load failed: {e}")

    def save_memory(self):
        """Saves active memory to JSON file."""
        try:
            with open(self.memory_file, 'w') as f:
                json.dump(self.data, f, indent=4)
        except Exception as e:
            logging.error(f"Memory Agent: Save failed: {e}")

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        action = task.get("action")
        
        if action == "recall":
            return {
                "result": self.data,
                "confidence": 1.0,
                "reasoning": "Direct memory retrieval"
            }
        
        elif action == "store":
            key = task.get("key")
            value = task.get("value")
            if key:
                self.data[key] = value
                self.save_memory()
                return {"result": "stored", "confidence": 1.0}
            
        elif action == "get_resume_plan":
            plan = persistent_memory.get_resume_plan()
            return {
                "result": plan,
                "confidence": plan.get("confidence", 0.0),
                "reasoning": "Retrieved from persistent session snapshot"
            }
            
        elif action == "get_habit_insights":
            insights = persistent_memory.get_habit_insights()
            return {"result": insights, "confidence": 1.0}

        return {"result": None, "confidence": 0.0, "reasoning": f"Unknown action: {action}"}

# Singleton instance
memory_agent = MemoryAgent()
