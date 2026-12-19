import win32gui
import win32process
import psutil
import logging
from .base_collector import BaseCollector
from ..environment_events import EnvTopics
from event_bus import bus

class DesktopCollector(BaseCollector):
    """Tracks active window and application."""
    def __init__(self, poll_interval: float = 1.5):
        super().__init__("Desktop", poll_interval)
        self._last_app = None
        self._last_title = None

    def collect(self):
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return

        title = win32gui.GetWindowText(hwnd) or ""
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            app_name = psutil.Process(pid).name().lower().replace(".exe", "")
        except Exception:
            app_name = "unknown"

        # Publish raw info for other collectors/engines to consume
        bus.publish(EnvTopics.RAW_WINDOW_INFO, {
            "title": title,
            "app": app_name,
            "pid": pid,
            "hwnd": hwnd
        })

        if app_name != self._last_app:
            payload = {"from": self._last_app, "to": app_name, "app_name": app_name}
            bus.publish(EnvTopics.APP_CHANGED, payload)
            # Canonical core topic for core/dashboard subscribers ("app_opened")
            bus.publish("app_opened", payload)
            self._last_app = app_name

        if title != self._last_title:
            bus.publish(EnvTopics.WINDOW_CHANGED, {"title": title, "app": app_name})
            self._last_title = title
