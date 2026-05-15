import ctypes
import logging
from .base_collector import BaseCollector
from ..environment_events import EnvTopics
from core.event_bus import bus

class IdleCollector(BaseCollector):
    """Detects user idle state using Windows GetLastInputInfo."""
    def __init__(self, poll_interval: float = 5.0):
        super().__init__("Idle", poll_interval)
        self._last_idle_state = False

    def get_idle_seconds(self) -> float:
        try:
            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
            lii = LASTINPUTINFO()
            lii.cbSize = ctypes.sizeof(lii)
            ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii))
            millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
            return max(millis / 1000.0, 0.0)
        except Exception:
            return 0.0

    def collect(self):
        idle_secs = self.get_idle_seconds()
        bus.publish(EnvTopics.RAW_IDLE, {"seconds": idle_secs})
        
        # Idle threshold (e.g. 120s as in context_engine)
        is_idle = idle_secs >= 120
        if is_idle != self._last_idle_state:
            bus.publish(EnvTopics.USER_IDLE_STATE, {"idle": is_idle, "seconds": idle_secs})
            self._last_idle_state = is_idle
