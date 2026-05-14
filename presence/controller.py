import time
from typing import Optional
from .models import PresenceState

class StateTransitionController:
    """
    Manages state transitions to prevent rapid switching,
    applying debounce and cooldown logic.
    """
    def __init__(self, debounce_seconds: float = 3.0, cooldown_seconds: float = 5.0):
        self.debounce_seconds = debounce_seconds
        self.cooldown_seconds = cooldown_seconds
        
        self._pending_state: Optional[PresenceState] = None
        self._pending_state_time: float = 0.0
        
        self._last_transition_time: float = 0.0
        
    def request_transition(self, proposed_state: PresenceState, current_state: PresenceState) -> bool:
        """
        Evaluates whether a proposed transition should be accepted.
        Returns True if the system should transition to the proposed_state.
        """
        now = time.time()
        
        # If there's no actual change, clear any pending state and deny transition
        if proposed_state == current_state:
            self._pending_state = None
            return False
            
        # High priority or interactive states bypass strict cooldown/debounce
        # For instance, if an incoming call happens, switch immediately.
        if proposed_state in (PresenceState.MEETING_MODE,):
            self._last_transition_time = now
            self._pending_state = None
            return True
            
        # Debounce logic: ensures the state remains stable for a given duration
        if self._pending_state != proposed_state:
            self._pending_state = proposed_state
            self._pending_state_time = now
            return False
            
        if now - self._pending_state_time < self.debounce_seconds:
            return False
            
        # Cooldown logic: prevents rapid switching between different confirmed states
        if now - self._last_transition_time < self.cooldown_seconds:
            # We might want asymmetric cooldowns (e.g. fast transition TO active, slow TO idle)
            # but for now, generic cooldown.
            return False
            
        # Transition accepted
        self._last_transition_time = now
        self._pending_state = None
        return True
