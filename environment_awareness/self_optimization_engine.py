import logging
import time
import threading
from core.event_bus import bus, Event
from .environment_events import EnvTopics

class SelfOptimizationEngine:
    """Monitors JARVIS's own latency and health (Phase 5)."""
    def __init__(self, environment_manager):
        self.logger = logging.getLogger("EnvAwareness.SelfOptimization")
        self.env_manager = environment_manager
        self.stop_event = threading.Event()
        self.thread = None

    def start(self):
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.thread.start()
        self.logger.info("Self Optimization Engine started")

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1.0)

    def _monitor_loop(self):
        while not self.stop_event.is_set():
            # Check collector health
            for name, collector in self.env_manager.collectors.items():
                if not collector.health.is_running:
                    self.logger.warning(f"Collector {name} is down. Attempting self-repair.")
                    try:
                        collector.start()
                        bus.publish(EnvTopics.HEALTH_SELF_REPAIR, {"subsystem": name, "status": "restarted"})
                    except:
                        pass
            
            # Monitoring for high CPU usage in the collectors
            # (In a real system, we'd adjust polling intervals dynamically)
            
            self.stop_event.wait(60) # Run every minute
