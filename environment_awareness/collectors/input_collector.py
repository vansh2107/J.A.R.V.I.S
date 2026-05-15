import time
import logging
import win32api
from .base_collector import BaseCollector
from ..environment_events import EnvTopics
from core.event_bus import bus

class InputCollector(BaseCollector):
    """
    Monitors high-level input patterns (mouse movement, key activity).
    Does NOT log keystrokes (privacy first).
    """
    def __init__(self, poll_interval: float = 0.5):
        super().__init__("Input", poll_interval)
        self.last_pos = (0, 0)
        self.movement_history = []
        self.key_activity_history = []
        
        # Sampling window for randomness/consistency
        self.WINDOW_SIZE = 20 

    def collect(self):
        # 1. Mouse movement
        try:
            curr_pos = win32api.GetCursorPos()
            moved = curr_pos != self.last_pos
            if moved:
                # Calculate distance as a rough measure of "randomness" later
                dist = ((curr_pos[0] - self.last_pos[0])**2 + (curr_pos[1] - self.last_pos[1])**2)**0.5
                self.movement_history.append(dist)
                self.last_pos = curr_pos
            else:
                self.movement_history.append(0)
        except:
            pass

        # 2. Key activity (Check common keys to see if user is active)
        # This is a VERY rough heuristic to avoid global hooks
        any_key = False
        for key in range(0x08, 0x90): # Range covering most keys
            if win32api.GetAsyncKeyState(key) != 0:
                any_key = True
                break
        
        self.key_activity_history.append(1 if any_key else 0)

        # Keep history window manageable
        if len(self.movement_history) > self.WINDOW_SIZE:
            self.movement_history.pop(0)
        if len(self.key_activity_history) > self.WINDOW_SIZE:
            self.key_activity_history.pop(0)

        # Publish aggregate metrics
        if len(self.movement_history) == self.WINDOW_SIZE:
            active_movements = sum(1 for d in self.movement_history if d > 0)
            avg_dist = sum(self.movement_history) / max(active_movements, 1)
            typing_freq = sum(self.key_activity_history) / self.WINDOW_SIZE
            
            bus.publish("env.raw.input", {
                "mouse_activity": active_movements / self.WINDOW_SIZE,
                "avg_mouse_dist": avg_dist,
                "typing_frequency": typing_freq
            })
