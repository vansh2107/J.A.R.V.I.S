import logging
import time
from event_bus import bus, Event
from .environment_events import EnvTopics

class PresenceEngine:
    """Integrates desktop and phone presence (Phase 2)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.Presence")
        self.presence = "unknown"
        self.desktop_active = True
        self.phone_active = False
        self.last_desktop_input = time.time()

    def start(self):
        bus.subscribe(EnvTopics.USER_IDLE_STATE, self._on_desktop_idle)
        bus.subscribe("env.raw.idle", self._on_raw_idle)
        # Placeholder for FRIDAY/Mobile events
        bus.subscribe("friday.presence_update", self._on_phone_update)
        self.logger.info("Presence Engine started")

    def stop(self):
        bus.unsubscribe(EnvTopics.USER_IDLE_STATE, self._on_desktop_idle)
        bus.unsubscribe("env.raw.idle", self._on_raw_idle)
        bus.unsubscribe("friday.presence_update", self._on_phone_update)

    def _on_desktop_idle(self, event: Event):
        is_idle = event.payload.get("idle")
        self.desktop_active = not is_idle
        self._derive_presence()

    def _on_raw_idle(self, event: Event):
        if event.payload.get("seconds", 0) < 5:
            self.last_desktop_input = time.time()
            if not self.desktop_active:
                self.desktop_active = True
                self._derive_presence()

    def _on_phone_update(self, event: Event):
        # Stub for FRIDAY integration
        self.phone_active = event.payload.get("active", False)
        self._derive_presence()

    def _derive_presence(self):
        old_presence = self.presence
        
        if self.desktop_active:
            self.presence = "active_on_desktop"
        elif self.phone_active:
            self.presence = "active_on_phone"
        else:
            idle_time = time.time() - self.last_desktop_input
            if idle_time > 3600: # 1 hour
                self.presence = "away"
                if 23 <= time.localtime().tm_hour or time.localtime().tm_hour <= 6:
                    self.presence = "asleep"
            else:
                self.presence = "idle"

        if self.presence != old_presence:
            # Dual publish: "presence_changed" is the canonical core topic
            # (core subscribers, dashboard, operational memory); the dotted
            # "env.*" topic keeps in-subsystem consumers on EnvTopics working.
            payload = {"from": old_presence, "to": self.presence,
                       "new_state": self.presence, "device": "desktop"}
            bus.publish("presence_changed", payload)
            bus.publish(EnvTopics.PRESENCE_CHANGED, payload)
