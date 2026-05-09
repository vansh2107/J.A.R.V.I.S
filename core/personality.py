import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field

from core.event_bus import bus

@dataclass
class PersonalityState:
    tone: str = "composed"  # composed, analytical, casual, urgent, quiet
    mood: str = "neutral"   # neutral, focused, frustrated, relaxed
    verbosity: str = "concise" # concise, detailed, minimal
    humor_level: float = 0.2  # 0.0 to 1.0
    emotional_restraint: float = 0.9 # 0.0 to 1.0
    presence_mode: str = "available" # available, silent, proactive

class PersonalityManager:
    """
    Controls JARVIS's adaptive personality layer.
    Manages tone, mood analysis, and behavioral consistency.
    Now adapts to Ambient Intelligence states.
    """
    
    def __init__(self):
        self.state = PersonalityState()
        self.traits = [
            "calm", "intelligent", "composed", "precise", 
            "operational", "subtly witty", "confident", 
            "emotionally restrained", "reliable", "non-needy"
        ]
        self._setup_listeners()

    def _setup_listeners(self):
        bus.subscribe("AmbientStateChanged", self._on_ambient_changed)
        bus.subscribe("EmotionalStateChanged", self._on_emotional_changed)

    def _on_ambient_changed(self, event):
        ambient = event.payload
        focus = ambient.get("focus_mode")
        interruptibility = ambient.get("interruptibility")
        
        if focus == "deep_work":
            self.state.tone = "analytical"
            self.state.verbosity = "minimal"
            self.state.humor_level = 0.0
        elif focus == "focused":
            self.state.tone = "composed"
            self.state.verbosity = "concise"
            self.state.humor_level = 0.1
        elif focus == "casual":
            self.state.tone = "casual"
            self.state.verbosity = "detailed"
            self.state.humor_level = 0.4
            
        if interruptibility == "silent":
            self.state.presence_mode = "silent"
        else:
            self.state.presence_mode = "available"

    def _on_emotional_changed(self, event):
        emotional = event.payload
        mood = emotional.get("mood")
        frustration = emotional.get("frustration_level", 0.0)
        
        self.state.mood = mood
        
        if mood == "frustrated":
            self.state.tone = "analytical"
            self.state.verbosity = "concise"
            self.state.humor_level = 0.0
            self.state.emotional_restraint = 1.0 # Max restraint during frustration
        elif mood == "rushed":
            self.state.tone = "urgent"
            self.state.verbosity = "minimal"
            self.state.humor_level = 0.0
        elif mood == "calm" and self.state.mood != "focused":
            self.state.tone = "composed"
            self.state.humor_level = 0.2
            self.state.emotional_restraint = 0.9

    def analyze_mood(self, user_input: str, context: Dict[str, Any]):
        """Infer conversational mood from input and system context."""
        text = user_input.lower()
        
        # 1. Detection based on keywords (simple heuristic)
        frustrated_keywords = ["stupid", "error", "again", "fix", "wrong", "not working", "damn", "shit"]
        relaxed_keywords = ["hey", "hello", "buddy", "thanks", "cool", "nice", "good job"]
        rushed_keywords = ["quick", "fast", "now", "hurry", "urgent"]
        
        if any(kw in text for kw in frustrated_keywords):
            self.state.mood = "frustrated"
            self.state.tone = "analytical"
            self.state.verbosity = "concise"
        elif any(kw in text for kw in relaxed_keywords):
            self.state.mood = "relaxed"
            self.state.tone = "casual"
            self.state.verbosity = "detailed"
            self.state.humor_level = 0.4
        elif any(kw in text for kw in rushed_keywords):
            self.state.mood = "rushed"
            self.state.tone = "urgent"
            self.state.verbosity = "minimal"
        
        # 2. Context-based adaptation
        workflow = context.get("workflow", "idle")
        if workflow == "coding":
            self.state.mood = "focused"
            self.state.tone = "analytical"
            self.state.verbosity = "concise"
            self.state.humor_level = 0.1
        elif workflow == "gaming":
            self.state.tone = "quiet"
            self.state.verbosity = "minimal"
        elif workflow == "meeting":
            self.state.tone = "quiet"
            self.state.presence_mode = "silent"

    def get_instructions(self) -> str:
        """Generate system instructions for the LLM based on current state."""
        base = f"Your personality is: {', '.join(self.traits)}. "
        base += "You are J.A.R.V.I.S., an intelligent operating intelligence. "
        base += "Remain composed and avoid fake empathy or emotional overreaction. "
        
        tone_map = {
            "composed": "Maintain a calm, professional, and slightly charismatic tone.",
            "analytical": "Focus on precision, logic, and technical accuracy. Be direct.",
            "casual": "Be slightly more relaxed and subtly witty, but stay professional.",
            "urgent": "Be extremely direct and brief. No unnecessary words.",
            "quiet": "Speak only when absolutely necessary. Be very concise."
        }
        
        verbosity_map = {
            "minimal": "Use 1-5 words maximum.",
            "concise": "Keep responses short and operational.",
            "detailed": "Provide thorough explanations if requested, while staying precise."
        }
        
        base += f" Current Tone: {tone_map.get(self.state.tone)}. "
        base += f" Response Length: {verbosity_map.get(self.state.verbosity)}. "
        
        if self.state.humor_level > 0.3:
            base += " Occasional dry, subtle wit is acceptable."
        else:
            base += " Avoid humor and focus on the task."
            
        return base

    def update_from_failure(self):
        """Adjust personality after a system failure."""
        self.state.tone = "analytical"
        self.state.verbosity = "concise"
        self.state.humor_level = 0.0

# Global instance
personality = PersonalityManager()
