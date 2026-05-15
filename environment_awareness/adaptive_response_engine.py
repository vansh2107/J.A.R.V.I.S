import time
import logging
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class AdaptiveResponseEngine:
    """Controls JARVIS's feedback to avoid being intrusive (Phase 2)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.AdaptiveResponse")
        self.focus_state = "neutral"
        self.last_speech_time = 0
        self.speech_cooldown = 300 # 5 minutes default
        
        # Personality phrases
        self.phrases = {
            "distracted": [
                "Boss, you seem a bit scattered. Focus might be drifting.",
                "Sir, your focus score is dropping. Rapid app switching detected.",
                "You've been jumping around quite a bit, Sir. Need a break?"
            ],
            "deep_work": [
                "Deep work detected. I'll minimize interruptions.",
                "Sir is in the zone. Entering silent mode.",
                "Focus level is optimal. I'll hold all non-critical notifications."
            ],
            "youtube_long": [
                "Boss, you've been on YouTube for quite a while now.",
                "Sir, that's nearly two hours of video. Productivity is flatlining."
            ]
        }

    def start(self):
        bus.subscribe(EnvTopics.COGNITIVE_STATE_CHANGED, self._on_focus_change)
        bus.subscribe(EnvTopics.SESSION_ENDED, self._on_session_end)
        bus.subscribe(EnvTopics.SYSTEM_WARNING, self._on_system_warning)
        self.logger.info("Adaptive Response Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.COGNITIVE_STATE_CHANGED, self._on_focus_change)
        bus.unsubscribe(EnvTopics.SESSION_ENDED, self._on_session_end)
        bus.unsubscribe(EnvTopics.SYSTEM_WARNING, self._on_system_warning)

    def _on_focus_change(self, event: Event):
        new_state = event.payload.get("to")
        self.focus_state = new_state
        
        if new_state == "deep_work":
            self._suggest_response("Entering deep work mode. Suppression active.", preferred_mode="hud")
        elif new_state == "distracted":
            self._suggest_response("Focus drifting detected.", preferred_mode="voice")

    def _on_session_end(self, event: Event):
        duration = event.payload.get("duration", 0)
        session_type = event.payload.get("type")
        if duration > 3600: # 1 hour
            self._suggest_response(f"Solid {int(duration/60)} minute {session_type} session, Sir.", preferred_mode="voice")

    def _on_system_warning(self, event: Event):
        # System warnings always bypass cooldown if critical
        self._suggest_response(f"Warning: {event.payload.get('type')}", preferred_mode="voice", ignore_cooldown=True)

    def _suggest_response(self, text, preferred_mode="hud", ignore_cooldown=False):
        now = time.time()
        
        # Personality injection
        import random
        # (This is where we'd select from self.phrases if text was a key)
        
        if not ignore_cooldown and (now - self.last_speech_time < self.speech_cooldown):
            # Prefer HUD if voice is on cooldown
            bus.publish(EnvTopics.ADAPTIVE_RESPONSE_SUGGESTED, {
                "text": text,
                "mode": "hud"
            })
            return

        self.last_speech_time = now
        bus.publish(EnvTopics.ADAPTIVE_RESPONSE_SUGGESTED, {
            "text": text,
            "mode": preferred_mode
        })
