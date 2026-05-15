import logging
import time
import threading
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class WatchdogManager:
    """Monitors engine heartbeats and performs self-healing (Phase 10)."""
    def __init__(self, environment_manager):
        self.logger = logging.getLogger("EnvAwareness.Watchdog")
        self.env_manager = environment_manager
        self.heartbeats = {} # engine_name -> last_heartbeat
        self.stop_event = threading.Event()
        self.thread = None

    def start(self):
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._watch_loop, daemon=True)
        self.thread.start()
        self.logger.info("Watchdog Manager started")

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1.0)

    def report_heartbeat(self, engine_name):
        self.heartbeats[engine_name] = time.time()

    def _watch_loop(self):
        while not self.stop_event.is_set():
            now = time.time()
            # In a real implementation, engines would call report_heartbeat()
            # For now, we monitor collector health as a proxy
            for name, collector in self.env_manager.collectors.items():
                if not collector.health.is_running:
                    self.logger.critical(f"CRITICAL: Collector {name} has stalled. Triggering emergency restart.")
                    try:
                        collector.start()
                        bus.publish(EnvTopics.HEALING_ACTION, {"subsystem": name, "action": "restart"})
                    except Exception as e:
                        self.logger.error(f"Restart failed: {e}")
            
            self.stop_event.wait(30)
