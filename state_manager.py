import threading
from typing import Any, Dict
from event_bus import bus as event_bus

class StateManager:
    """
    Single Source of Truth for global system state.
    """
    def __init__(self):
        self._state: Dict[str, Any] = {
            "system_status": "initializing",
            "active_app": None,
            "media_playing": False,
            "focus_mode": False,
            "last_action_target": None,
            "tts_enabled": True,
        }
        self._lock = threading.RLock()

    def update_state(self, key: str, value: Any):
        with self._lock:
            old_value = self._state.get(key)
            if old_value != value:
                self._state[key] = value
                event_bus.publish("STATE_CHANGED", {"key": key, "old_value": old_value, "new_value": value})
                event_bus.publish(f"STATE_{key.upper()}_CHANGED", {"value": value})

    def get_state(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._state.get(key, default)

    def get_all_state(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._state)

state_manager = StateManager()
