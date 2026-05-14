import time
import logging
import copy
from typing import Dict, Any, List, Optional

from core.event_bus import bus, Event
from .models import PresenceContext, PresenceState
from .aggregator import SignalAggregator
from .resolver import StateResolver
from .controller import StateTransitionController

logger = logging.getLogger("PresenceManager")

class PresenceManager:
    """
    Centralized PresenceManager for the JARVIS ecosystem.
    Tracks state history, handles event bus pub/sub, and emits structured presence events.
    """
    def __init__(self):
        self.aggregator = SignalAggregator()
        self.resolver = StateResolver()
        self.controller = StateTransitionController(debounce_seconds=3.0, cooldown_seconds=5.0)
        
        self.context = PresenceContext()
        self.history_buffer: List[PresenceContext] = []
        self.max_history = 100
        
        self._subscribe_to_events()
        
    def _subscribe_to_events(self):
        """Subscribes to all relevant ecosystem events."""
        # Generic user interactions
        bus.subscribe("app_opened", self._on_app_opened)
        bus.subscribe("user_idle", self._on_user_idle)
        bus.subscribe("user_active", self._on_user_active)
        bus.subscribe("incoming_call", self._on_incoming_call)
        
        # Raw system signals
        bus.subscribe("vision_signal", self._on_vision_signal)
        bus.subscribe("friday_signal", self._on_friday_signal)
        bus.subscribe("screen_context_changed", self._on_screen_context_changed)

    def _on_app_opened(self, event: Event):
        app_name = event.payload.get("to", "")
        if app_name:
            self.aggregator.update_desktop_signal("active_window", app_name)
            self._evaluate_state()

    def _on_user_idle(self, event: Event):
        self.aggregator.update_desktop_signal("idle_duration", event.payload.get("seconds", 0.0))
        self._evaluate_state()

    def _on_user_active(self, event: Event):
        self.aggregator.update_desktop_signal("idle_duration", 0.0)
        self.aggregator.update_desktop_signal("keyboard_active", True)
        self._evaluate_state()
        
    def _on_incoming_call(self, event: Event):
        self.aggregator.update_mobile_signal("incoming_call", True)
        self._evaluate_state()

    def _on_vision_signal(self, event: Event):
        sig_type = event.payload.get("type")
        val = event.payload.get("value")
        if sig_type:
            self.aggregator.update_desktop_signal(sig_type, val)
            self._evaluate_state()
            
    def _on_friday_signal(self, event: Event):
        sig_type = event.payload.get("type")
        val = event.payload.get("value")
        if sig_type:
            self.aggregator.update_mobile_signal(sig_type, val)
            self._evaluate_state()
            
    def _on_screen_context_changed(self, event: Event):
        self.aggregator.update_desktop_signal("active_window", event.payload.get("app_name", ""))
        self._evaluate_state()

    def _evaluate_state(self):
        """Triggers the resolution of the current state and handles any necessary transitions."""
        snapshot = self.aggregator.get_snapshot()
        proposed_state, confidence, device, metadata = self.resolver.resolve_state(snapshot)
        
        if self.controller.request_transition(proposed_state, self.context.current_state):
            self._perform_transition(proposed_state, confidence, device, metadata)

    def _perform_transition(self, new_state: PresenceState, confidence: float, device: str, metadata: Dict[str, Any]):
        """Executes a confirmed state transition, updating context and firing events."""
        old_state = self.context.current_state
        now = time.time()
        
        # Snapshot current state to history buffer
        self.history_buffer.append(copy.deepcopy(self.context))
        if len(self.history_buffer) > self.max_history:
            self.history_buffer.pop(0)
            
        # Update current context
        self.context.previous_state = old_state
        self.context.current_state = new_state
        self.context.state_start_time = now
        self.context.confidence_score = confidence
        self.context.active_device = device
        self.context.activity_metadata = metadata
        
        logger.info(f"Presence changed: {old_state.value} -> {new_state.value} (conf: {confidence:.2f})")
        
        # Emit primary event
        bus.publish(
            Event(
                event_type="presence_changed",
                payload={
                    "old_state": old_state.value,
                    "new_state": new_state.value,
                    "device": device,
                    "confidence": confidence,
                    "metadata": metadata
                },
                source_agent="presence_engine"
            )
        )
        
        # Emit semantic lifecycle events
        inactive_states = (PresenceState.AWAY, PresenceState.AFK, PresenceState.IDLE)
        active_states = (PresenceState.ACTIVE, PresenceState.CODING, PresenceState.GAMING, PresenceState.WATCHING_MEDIA)
        
        if new_state in active_states and old_state in inactive_states:
            bus.publish(Event(event_type="user_returned", payload={"state": new_state.value}, source_agent="presence_engine"))
            
        if new_state in inactive_states and old_state not in inactive_states:
            bus.publish(Event(event_type="user_idle", payload={"state": new_state.value}, source_agent="presence_engine"))
            
        activity_states = (PresenceState.CODING, PresenceState.GAMING, PresenceState.WATCHING_MEDIA, PresenceState.MEETING_MODE)
        if new_state in activity_states:
            bus.publish(Event(event_type="activity_started", payload={"activity": new_state.value, "metadata": metadata}, source_agent="presence_engine"))
            
        if old_state in activity_states and new_state != old_state:
            bus.publish(Event(event_type="activity_stopped", payload={"activity": old_state.value}, source_agent="presence_engine"))

    # Public API Properties
    @property
    def current_state(self) -> PresenceState:
        return self.context.current_state

    @property
    def previous_state(self) -> Optional[PresenceState]:
        return self.context.previous_state

    @property
    def state_duration(self) -> float:
        return self.context.state_duration

    @property
    def confidence_score(self) -> float:
        return self.context.confidence_score

    @property
    def active_device(self) -> str:
        return self.context.active_device

    @property
    def activity_metadata(self) -> Dict[str, Any]:
        return self.context.activity_metadata
