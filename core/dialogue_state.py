import time
import threading
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field

@dataclass
class DialogueTurn:
    user_input: str
    system_response: Optional[str] = None
    intent: Optional[str] = None
    entities: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

@dataclass
class TaskContext:
    intent: str
    entities: Dict[str, Any]
    status: str = "active"  # active, paused, completed
    step: int = 0
    data: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)

class DialogueStateManager:
    """
    Maintains the real-time state of the conversation.
    Handles history, entity carry-forward, and task stacking.
    Fully thread-safe.
    """
    
    def __init__(self, max_history: int = 10):
        self.history: List[DialogueTurn] = []
        self.max_history = max_history
        self.active_tasks: List[TaskContext] = [] # Stack of tasks
        self.resolved_entities: Dict[str, Any] = {
            "last_app": None,
            "last_file": None,
            "last_contact": None,
            "last_workflow": None,
            "last_media": None
        }
        self._lock = threading.Lock()

    def add_turn(self, user_input: str, intent: str = None, entities: Dict = None):
        """Record a new turn in the conversation."""
        with self._lock:
            turn = DialogueTurn(user_input=user_input, intent=intent, entities=entities or {})
            self.history.append(turn)
            if len(self.history) > self.max_history:
                self.history.pop(0)
                
            # Update resolved entities from this turn
            if entities:
                self._update_resolved_entities_unlocked(entities)

    def _update_resolved_entities_unlocked(self, entities: Dict):
        """Update the entity memory for reference resolution (internal use)."""
        if "app" in entities: self.resolved_entities["last_app"] = entities["app"]
        if "file" in entities: self.resolved_entities["last_file"] = entities["file"]
        if "contact" in entities: self.resolved_entities["last_contact"] = entities["contact"]
        if "workflow" in entities: self.resolved_entities["last_workflow"] = entities["workflow"]
        if "media" in entities: self.resolved_entities["last_media"] = entities["media"]

    def update_last_response(self, response: str):
        """Update the last turn with the system's response."""
        with self._lock:
            if self.history:
                self.history[-1].system_response = response

    def push_task(self, intent: str, entities: Dict):
        """Push a new task onto the stack, pausing current one if exists."""
        with self._lock:
            if self.active_tasks:
                self.active_tasks[-1].status = "paused"
            
            task = TaskContext(intent=intent, entities=entities)
            self.active_tasks.append(task)

    def pop_task(self):
        """Remove completed task and resume previous one."""
        with self._lock:
            if self.active_tasks:
                self.active_tasks.pop()
                if self.active_tasks:
                    self.active_tasks[-1].status = "active"

    def get_active_task(self) -> Optional[TaskContext]:
        """Get the current top-level task."""
        with self._lock:
            return self.active_tasks[-1] if self.active_tasks else None

    def get_dialogue_context(self) -> Dict[str, Any]:
        """Get a summary of the current dialogue state for the AI."""
        with self._lock:
            active_task_dict = None
            if self.active_tasks:
                active_task_dict = self.active_tasks[-1].__dict__.copy()
            return {
                "history": [
                    {"user": t.user_input, "jarvis": t.system_response, "intent": t.intent}
                    for t in self.history
                ],
                "resolved_entities": self.resolved_entities.copy(),
                "active_task": active_task_dict,
                "task_stack_depth": len(self.active_tasks)
            }

    def clear(self):
        """Reset the dialogue state."""
        with self._lock:
            self.history = []
            self.active_tasks = []
            self.resolved_entities = {k: None for k in self.resolved_entities}

# Global instance
dialogue_state = DialogueStateManager()
