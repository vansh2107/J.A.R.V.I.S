import logging
import time
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
from core.event_bus import bus, EventPriority

@dataclass
class AmbientState:
    presence: str = "active"     # active, idle, away
    focus_mode: str = "casual"   # casual, focused, deep_work
    workflow: str = "idle"       # coding, gaming, meeting, etc.
    interruptibility: str = "high" # high, medium, low, silent
    environment_mode: str = "day" # day, night
    notification_policy: str = "normal" # normal, minimal, critical_only

class AmbientManager:
    """
    Coordinates J.A.R.V.I.S ambient intelligence.
    Tracks presence, focus, and interruption sensitivity.
    """
    
    def __init__(self):
        self.state = AmbientState()
        self._last_user_activity = time.time()
        self._setup_listeners()

    def _setup_listeners(self):
        """Subscribe to low-level context events to infer ambient state."""
        bus.subscribe("UserIdle", self._on_user_idle)
        bus.subscribe("UserActive", self._on_user_active)
        bus.subscribe("WorkflowChanged", self._on_workflow_changed)
        bus.subscribe("AppChanged", self._on_app_changed)

    def _on_user_idle(self, event):
        self.state.presence = "idle"
        self._update_and_publish()

    def _on_user_active(self, event):
        was_idle = self.state.presence == "idle"
        self.state.presence = "active"
        self._last_user_activity = time.time()
        
        if was_idle:
            # Welcome back event
            bus.publish("UserReturned", {"last_activity": self._last_user_activity}, priority=EventPriority.LOW)
            
        self._update_and_publish()

    def _on_workflow_changed(self, event):
        new_wf = event.payload.get("to", "idle")
        self.state.workflow = new_wf
        
        # Infer focus mode and interruptibility
        if new_wf in ["coding", "designing", "data work"]:
            self.state.focus_mode = "deep_work"
            self.state.interruptibility = "low"
            self.state.notification_policy = "minimal"
        elif new_wf in ["meeting", "presentation"]:
            self.state.focus_mode = "focused"
            self.state.interruptibility = "silent"
            self.state.notification_policy = "critical_only"
        elif new_wf == "gaming":
            self.state.focus_mode = "focused"
            self.state.interruptibility = "low"
            self.state.notification_policy = "minimal"
        else:
            self.state.focus_mode = "casual"
            self.state.interruptibility = "high"
            self.state.notification_policy = "normal"
            
        self._update_and_publish()

    def _on_app_changed(self, event):
        # Additional logic for specific apps can go here
        pass

    def _update_and_publish(self):
        """Publish the current ambient state for other systems to adapt."""
        bus.publish("AmbientStateChanged", self.state.__dict__, priority=EventPriority.MEDIUM)

    def can_interrupt(self, urgency: str = "normal") -> bool:
        """Determine if J.A.R.V.I.S is allowed to speak or notify."""
        if self.state.interruptibility == "silent":
            return urgency == "critical"
        if self.state.interruptibility == "low":
            return urgency in ["high", "critical"]
        return True

# Global instance
ambient = AmbientManager()
