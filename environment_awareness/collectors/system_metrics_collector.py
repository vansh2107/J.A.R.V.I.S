import psutil
from .base_collector import BaseCollector
from ..environment_events import EnvTopics
from core.event_bus import bus

class SystemMetricsCollector(BaseCollector):
    """Tracks CPU, RAM, and Battery metrics."""
    def __init__(self, poll_interval: float = 10.0):
        super().__init__("SystemMetrics", poll_interval)

    def collect(self):
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.virtual_memory().percent
        batt = psutil.sensors_battery()
        
        metrics = {
            "cpu": cpu,
            "ram": ram,
            "battery": batt.percent if batt else 100,
            "charging": batt.power_plugged if batt else True
        }
        
        bus.publish(EnvTopics.RAW_METRICS, metrics)
        
        # Check for critical states to emit warnings
        if cpu > 90 or ram > 90:
            bus.publish(EnvTopics.SYSTEM_WARNING, {
                "type": "high_resource_usage",
                "cpu": cpu,
                "ram": ram
            })
