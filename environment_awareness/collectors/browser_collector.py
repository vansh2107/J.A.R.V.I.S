import re
import time
from .base_collector import BaseCollector
from ..environment_events import EnvTopics
from core.event_bus import bus, Event

class BrowserCollector(BaseCollector):
    """Tracks browser domains and tab switches."""
    def __init__(self, poll_interval: float = 2.0):
        super().__init__("Browser", poll_interval)
        self._last_domain = None
        self._last_title = None
        self._switch_times = []  # Timestamps of tab switches in the last 60 seconds
        
        # Well-known browser processes
        self.browsers = ("chrome", "brave", "msedge", "firefox", "opera")
        
        # Subscribe to RAW_WINDOW_INFO from DesktopCollector to avoid duplicate polling
        bus.subscribe(EnvTopics.RAW_WINDOW_INFO, self._on_window_info)

    def _on_window_info(self, event: Event):
        data = event.payload
        app = data.get("app", "")
        title = data.get("title", "")
        
        is_browser = any(b in app for b in self.browsers)
        if not is_browser:
            return

        domain = self._extract_domain(title)
        
        if domain != self._last_domain:
            bus.publish(EnvTopics.BROWSER_DOMAIN_CHANGED, {"domain": domain})
            self._last_domain = domain

        if title != self._last_title:
            # Tab switch detected
            self._switch_times.append(time.time())
            self._last_title = title
            self._clean_switch_history()
            
            # Emit switch rate
            bus.publish(EnvTopics.RAW_WINDOW_INFO, {"tab_switch": True}) # Legacy signal or internal

    def _clean_switch_history(self):
        now = time.time()
        self._switch_times = [t for t in self._switch_times if now - t < 60]

    def get_switch_rate(self) -> int:
        self._clean_switch_history()
        return len(self._switch_times)

    def _extract_domain(self, title: str) -> str:
        """Extract domain from window title (Heuristic)."""
        # Common patterns: "GitHub - ...", "YouTube - ...", "Google Search - ..."
        # Real implementation would use accessibility APIs or browser extensions
        # For now, we use a simplified version of the logic from context_engine.py
        lower_title = title.lower()
        if "github" in lower_title: return "github.com"
        if "youtube" in lower_title: return "youtube.com"
        if "google" in lower_title: return "google.com"
        if "stackoverflow" in lower_title: return "stackoverflow.com"
        if "chatgpt" in lower_title: return "openai.com"
        if "claude" in lower_title: return "anthropic.com"
        
        # Try to find something that looks like a domain or site name
        parts = re.split(r"\s[-–|]\s", title)
        if len(parts) >= 2:
            return parts[-1].strip().lower()
        return "unknown"

    def collect(self):
        # We primarily rely on events from DesktopCollector to avoid duplicate polling
        # But we can still emit the rate periodically
        bus.publish("env.browser.metrics", {"switch_rate": self.get_switch_rate()})
