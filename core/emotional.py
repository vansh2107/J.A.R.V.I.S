import time
import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from event_bus import bus, EventPriority

@dataclass
class EmotionalState:
    mood: str = "calm" # calm, frustrated, rushed, focused, tired, overloaded
    frustration_level: float = 0.0 # 0.0 to 1.0
    stress_confidence: float = 0.0
    last_update: float = field(default_factory=time.time)

class EmotionalIntelligence:
    """
    Subtly infer user emotional state and situational context.
    Adapts interaction behavior without emotional manipulation.
    """
    
    def __init__(self):
        self.state = EmotionalState()
        self._recent_failures = []
        self._command_history = []
        self._setup_listeners()

    def _setup_listeners(self):
        """Monitor events for emotional signals."""
        bus.subscribe("ActionFailed", self._on_action_failed)
        bus.subscribe("UserCommandReceived", self._on_user_command)
        bus.subscribe("IntentStarted", self._on_intent_started)

    def _on_action_failed(self, event):
        self._recent_failures.append(time.time())
        self._analyze_frustration()

    def _on_user_command(self, event):
        text = event.payload.get("input") or event.payload.get("command") or ""
        text = str(text).lower()
        self._command_history.append({"text": text, "time": time.time()})
        
        # Trim history
        if len(self._command_history) > 10:
            self._command_history.pop(0)
            
        self._analyze_frustration()
        self._analyze_urgency(text)

    def _on_intent_started(self, event):
        # Reset frustration slightly on new successful intent start if desired
        pass

    def _analyze_frustration(self):
        now = time.time()
        
        # Signal 1: Frequent failures
        recent_fails = [t for t in self._recent_failures if now - t < 120]
        fail_score = min(1.0, len(recent_fails) / 3.0)
        
        # Signal 2: Repeated commands or corrections
        repeat_score = 0.0
        if len(self._command_history) >= 2:
            last = self._command_history[-1]["text"]
            prev = self._command_history[-2]["text"]
            # Simple similarity or "not that" / "again" detection
            if any(kw in last for kw in ["again", "wrong", "not that", "stop", "no"]):
                repeat_score = 0.6
            if last == prev:
                repeat_score = 0.8
                
        new_frustration = max(fail_score, repeat_score)
        
        if new_frustration != self.state.frustration_level:
            self.state.frustration_level = new_frustration
            if new_frustration > 0.6:
                self.state.mood = "frustrated"
            elif new_frustration < 0.2 and self.state.mood == "frustrated":
                self.state.mood = "calm"
            self._publish_update()

    def _analyze_urgency(self, text: str):
        rushed_keywords = ["quick", "fast", "now", "hurry", "urgent", "asap"]
        if any(kw in text for kw in rushed_keywords):
            self.state.mood = "rushed"
            self._publish_update()

    def _publish_update(self):
        self.state.last_update = time.time()
        bus.publish("EmotionalStateChanged", self.state.__dict__, priority=EventPriority.MEDIUM)
        logging.info(f"Emotional: User mood inferred as {self.state.mood} (frustration: {self.state.frustration_level:.2f})")

# Global instance
emotional_intelligence = EmotionalIntelligence()
