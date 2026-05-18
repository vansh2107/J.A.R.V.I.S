import logging
import threading
import time
from typing import Dict, Any, Optional
from event_bus import bus, Event, EventPriority
from .environment_models import EnvironmentState
from .environment_events import EnvTopics

class StateAggregator:
    """Aggregates all environment events into a single unified state."""
    def __init__(self):
        self._state = EnvironmentState()
        self._lock = threading.Lock()
        self.logger = logging.getLogger("EnvAwareness.StateAggregator")
        
        # Mapping of event topics to update handlers
        self._handlers = {
            EnvTopics.APP_CHANGED: self._handle_app_changed,
            EnvTopics.WINDOW_CHANGED: self._handle_window_changed,
            EnvTopics.BROWSER_DOMAIN_CHANGED: self._handle_domain_changed,
            EnvTopics.USER_IDLE_STATE: self._handle_idle_changed,
            EnvTopics.RAW_IDLE: self._handle_raw_idle,
            EnvTopics.RAW_METRICS: self._handle_metrics,
            EnvTopics.FOCUS_SCORE_CHANGED: self._handle_focus_changed,
            EnvTopics.ACTIVITY_CLASSIFIED: self._handle_activity_changed,
            EnvTopics.PRESENCE_CHANGED: self._handle_presence_changed,
            EnvTopics.COGNITIVE_STATE_CHANGED: self._handle_cognitive_changed,
            EnvTopics.SESSION_STARTED: self._handle_session_started,
            EnvTopics.SESSION_ENDED: self._handle_session_ended,
            EnvTopics.ROUTINE_DETECTED: self._handle_routine_detected,
            EnvTopics.INTENT_PREDICTED: self._handle_intent_predicted,
            EnvTopics.TRUST_LEVEL_CHANGED: self._handle_trust_changed,
            EnvTopics.PERSONALITY_MODE_CHANGED: self._handle_personality_changed,
            EnvTopics.ATTENTION_FRAGMENTED: self._handle_attention_fragmented,
            EnvTopics.COGNITIVE_ORCHESTRATION_UPDATE: self._handle_orchestration,
            EnvTopics.AMBIENT_CONDITIONS_CHANGED: self._handle_ambient,
            EnvTopics.ROOM_MODE_CHANGED: self._handle_room_mode,
            EnvTopics.PHYSICAL_PRESENCE_CHANGED: self._handle_physical_presence,
            EnvTopics.SPATIAL_CONTEXT_UPDATED: self._handle_spatial,
            EnvTopics.PREDICTION_VALIDATED: self._handle_accuracy,
            EnvTopics.ECOSYSTEM_SYNC: self._handle_ecosystem_sync,
            "env.twin_updated": self._handle_twin_update,
            "env.raw.media": self._handle_raw_media,
            "env.browser.metrics": self._handle_browser_metrics
        }

    def start(self):
        self._dirty = False
        self._shutdown_evt = threading.Event()
        for topic, handler in self._handlers.items():
            bus.subscribe(topic, handler)
        self._publish_thread = threading.Thread(target=self._debounce_publish_loop, daemon=True, name="StateAggregatorDebouncer")
        self._publish_thread.start()
        self.logger.info("State Aggregator started with debounced aggregator publishing loop (1.5s interval)")

    def stop(self):
        if hasattr(self, "_shutdown_evt"):
            self._shutdown_evt.set()
        for topic, handler in self._handlers.items():
            bus.unsubscribe(topic, handler)
        if hasattr(self, "_publish_thread"):
            self._publish_thread.join(timeout=3)
        self.logger.info("State Aggregator stopped")

    def get_state(self) -> EnvironmentState:
        with self._lock:
            # Return a snapshot/copy
            return EnvironmentState(**self._state.__dict__)

    def _update_state(self, **kwargs):
        with self._lock:
            for key, value in kwargs.items():
                if hasattr(self._state, key):
                    setattr(self._state, key, value)
            self._state.last_updated = time.time()
            self._dirty = True

    def _debounce_publish_loop(self):
        while not self._shutdown_evt.is_set():
            time.sleep(1.5)
            with self._lock:
                if not self._dirty:
                    continue
                self._dirty = False
                state_dict = self._state.to_dict()
            try:
                bus.publish(EnvTopics.STATE_UPDATED, state_dict, priority=EventPriority.BACKGROUND)
            except Exception as e:
                self.logger.error(f"StateAggregator debouncer publish failed: {e}")

    def _handle_app_changed(self, event: Event):
        self._update_state(active_app=event.payload.get("to"))

    def _handle_window_changed(self, event: Event):
        self._update_state(active_window=event.payload.get("title"))

    def _handle_domain_changed(self, event: Event):
        self._update_state(browser_domain=event.payload.get("domain"))

    def _handle_idle_changed(self, event: Event):
        self._update_state(idle=event.payload.get("idle"), idle_seconds=event.payload.get("seconds", 0.0))

    def _handle_raw_idle(self, event: Event):
        self._update_state(idle_seconds=event.payload.get("seconds", 0.0))

    def _handle_metrics(self, event: Event):
        data = event.payload
        health = "stable"
        if data.get("cpu", 0) > 85 or data.get("ram", 0) > 85:
            health = "degraded"
        self._update_state(cpu_usage=data.get("cpu"), ram_usage=data.get("ram"), system_health=health)

    def _handle_focus_changed(self, event: Event):
        self._update_state(focus_score=event.payload.get("score"))

    def _handle_activity_changed(self, event: Event):
        data = event.payload
        self._update_state(current_activity=data.get("name"), activity_confidence=data.get("confidence"))

    def _handle_presence_changed(self, event: Event):
        self._update_state(presence=event.payload.get("to"))

    def _handle_cognitive_changed(self, event: Event):
        self._update_state(cognitive_state=event.payload.get("to"), focus_score=event.payload.get("score"))

    def _handle_session_started(self, event: Event):
        self._update_state(session_type=event.payload.get("type"), session_duration=0.0)

    def _handle_session_ended(self, event: Event):
        self._update_state(session_type=None, session_duration=event.payload.get("duration", 0.0))

    def _handle_routine_detected(self, event: Event):
        self._update_state(routine_context=event.payload.get("context"))

    def _handle_intent_predicted(self, event: Event):
        self._update_state(
            predicted_intent=event.payload.get("intent"),
            prediction_confidence=event.payload.get("confidence", 0.0)
        )

    def _handle_trust_changed(self, event: Event):
        self._update_state(trust_level=event.payload.get("level"))

    def _handle_personality_changed(self, event: Event):
        self._update_state(personality_mode=event.payload.get("to"))

    def _handle_attention_fragmented(self, event: Event):
        # We can update an attention_level or fire an alert
        self._update_state(attention_level=1.0 - (event.payload.get("rate") / 10.0))

    def _handle_orchestration(self, event: Event):
        # Log orchestration decisions
        self.logger.info(f"Orchestration Decision: {event.payload.get('decision')}")

    def _handle_ambient(self, event: Event):
        self._state.ambient.noise_db = event.payload.get("noise_level", 0.0)
        self._state.ambient.is_quiet = event.payload.get("is_quiet", True)
        self._state.room.state = event.payload.get("room_state", "quiet")

    def _handle_room_mode(self, event: Event):
        self._state.room.mode = event.payload.get("mode", "normal")

    def _handle_physical_presence(self, event: Event):
        self._state.physical_presence = event.payload.get("state", "desktop")

    def _handle_spatial(self, event: Event):
        self._state.spatial_context = event.payload.get("location", "workstation")

    def _handle_accuracy(self, event: Event):
        self._state.accuracy.prediction_count = event.payload.get("count", 0)
        self._state.accuracy.correct_predictions = int(event.payload.get("accuracy", 0) * self._state.accuracy.prediction_count)

    def _handle_ecosystem_sync(self, event: Event):
        self._state.ecosystem.last_sync = event.payload.get("timestamp", 0)
        self._state.ecosystem.active_devices = event.payload.get("devices", [])

    def _handle_twin_update(self, event: Event):
        # Internal twin update from digital_twin_engine
        data = event.payload
        self._state.digital_twin.current_goal = data.get("current_goal")
        self._state.digital_twin.stress_probability = data.get("stress_probability")
        self._state.digital_twin.engagement_level = data.get("engagement_level")

    def _handle_browser_metrics(self, event: Event):
        self._update_state(tab_switch_rate=event.payload.get("switch_rate", 0))

    def _handle_raw_media(self, event: Event):
        data = event.payload
        self._update_state(
            media_playing=data.get("playing"), 
            media_title=data.get("title"), 
            media_source=data.get("source")
        )
