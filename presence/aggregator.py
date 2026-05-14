import threading
import time
from typing import Dict, Any

class SignalAggregator:
    """
    Listens to signals from desktop (VISION) and mobile (FRIDAY)
    and aggregates them into a unified snapshot of the user's state.
    """
    def __init__(self):
        self.lock = threading.Lock()
        
        # Desktop Signals (VISION)
        self.desktop_active_window: str = ""
        self.desktop_fullscreen: bool = False
        self.desktop_keyboard_active: bool = False
        self.desktop_mouse_active: bool = False
        self.desktop_browser_media: bool = False
        self.desktop_idle_duration: float = 0.0
        self.desktop_last_activity: float = time.time()

        # Mobile Signals (FRIDAY)
        self.mobile_screen_unlocked: bool = False
        self.mobile_charging: bool = False
        self.mobile_battery: int = 100
        self.mobile_notification_burst: bool = False
        self.mobile_incoming_call: bool = False
        self.mobile_headset_connected: bool = False
        self.mobile_motion_active: bool = False
        self.mobile_last_activity: float = time.time()

    def update_desktop_signal(self, signal_type: str, value: Any):
        """Updates a specific desktop signal and adjusts the last activity timestamp."""
        with self.lock:
            if signal_type == "active_window":
                self.desktop_active_window = value
            elif signal_type == "fullscreen":
                self.desktop_fullscreen = value
            elif signal_type == "keyboard_active":
                self.desktop_keyboard_active = value
                if value:
                    self.desktop_last_activity = time.time()
            elif signal_type == "mouse_active":
                self.desktop_mouse_active = value
                if value:
                    self.desktop_last_activity = time.time()
            elif signal_type == "browser_media":
                self.desktop_browser_media = value
            elif signal_type == "idle_duration":
                self.desktop_idle_duration = value

    def update_mobile_signal(self, signal_type: str, value: Any):
        """Updates a specific mobile signal and adjusts the last activity timestamp."""
        with self.lock:
            if signal_type == "screen_unlocked":
                self.mobile_screen_unlocked = value
                if value:
                    self.mobile_last_activity = time.time()
            elif signal_type == "charging":
                self.mobile_charging = value
            elif signal_type == "battery_level":
                self.mobile_battery = value
            elif signal_type == "notification_burst":
                self.mobile_notification_burst = value
            elif signal_type == "incoming_call":
                self.mobile_incoming_call = value
            elif signal_type == "headset_connected":
                self.mobile_headset_connected = value
            elif signal_type == "motion_active":
                self.mobile_motion_active = value
                if value:
                    self.mobile_last_activity = time.time()

    def get_snapshot(self) -> Dict[str, Any]:
        """Returns a stable snapshot of all aggregated signals for state resolution."""
        with self.lock:
            return {
                "desktop_active_window": self.desktop_active_window,
                "desktop_fullscreen": self.desktop_fullscreen,
                "desktop_keyboard_active": self.desktop_keyboard_active,
                "desktop_mouse_active": self.desktop_mouse_active,
                "desktop_browser_media": self.desktop_browser_media,
                "desktop_idle_duration": self.desktop_idle_duration,
                "desktop_last_activity": self.desktop_last_activity,
                "mobile_screen_unlocked": self.mobile_screen_unlocked,
                "mobile_charging": self.mobile_charging,
                "mobile_battery": self.mobile_battery,
                "mobile_notification_burst": self.mobile_notification_burst,
                "mobile_incoming_call": self.mobile_incoming_call,
                "mobile_headset_connected": self.mobile_headset_connected,
                "mobile_motion_active": self.mobile_motion_active,
                "mobile_last_activity": self.mobile_last_activity,
            }
