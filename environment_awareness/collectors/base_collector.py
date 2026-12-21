import threading
import time
import logging
import traceback
from typing import Optional
from event_bus import bus
from ..environment_events import EnvTopics
from ..environment_models import CollectorHealth

class BaseCollector:
    """Base class for all environment collectors."""
    def __init__(self, name: str, poll_interval: float = 2.0):
        self.name = name
        self.poll_interval = poll_interval
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.health = CollectorHealth(name=name, is_running=False, last_poll=0.0)
        self.logger = logging.getLogger(f"EnvAwareness.Collector.{name}")

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name=f"EnvCollector-{self.name}", daemon=True)
        self._thread.start()
        self.health.is_running = True
        self.logger.info(f"Started {self.name} collector")

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)
        self.health.is_running = False
        self.logger.info(f"Stopped {self.name} collector")

    def _run(self):
        while not self._stop_event.is_set() and not getattr(bus, "is_shut_down", False):
            try:
                self.collect()
                self.health.last_poll = time.time()
                self.health.error_count = 0
            except Exception as e:
                self.health.error_count += 1
                self.health.last_error = str(e)
                self.logger.error(f"Error in {self.name}: {e}\n{traceback.format_exc()}")
                # Fail independently but report health (never into a retired bus)
                if not getattr(bus, "is_shut_down", False):
                    bus.publish(EnvTopics.COLLECTOR_HEALTH, self.health.__dict__)

            self._stop_event.wait(self.poll_interval)

    def collect(self):
        """Override this in subclasses."""
        raise NotImplementedError()

    def publish_health(self):
        bus.publish(EnvTopics.COLLECTOR_HEALTH, self.health.__dict__)
