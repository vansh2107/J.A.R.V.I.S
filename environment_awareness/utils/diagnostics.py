import logging
import json
from ..environment_manager import EnvironmentManager
from ..environment_models import EnvironmentState

logger = logging.getLogger("EnvAwareness.Diagnostics")

def print_current_state(manager: EnvironmentManager):
    """Prints a human-readable diagnostic of the current environment state."""
    state = manager.get_current_state()
    
    report = [
        "=== ENVIRONMENT AWARENESS DIAGNOSTICS ===",
        f"Active App: {state.active_app}",
        f"Active Window: {state.active_window}",
        f"Domain: {state.browser_domain}",
        f"Current Activity: {state.current_activity} ({state.activity_confidence*100:.1f}%)",
        f"Focus Score: {state.focus_score:.2f}",
        f"Idle: {state.idle} ({state.idle_seconds:.1f}s)",
        f"System Health: {state.system_health} (CPU: {state.cpu_usage}%, RAM: {state.ram_usage}%)",
        f"Media: {'Playing' if state.media_playing else 'Paused/Stopped'} - {state.media_title}",
        "========================================"
    ]
    
    for line in report:
        print(line)
        logger.debug(line)

def get_health_summary(manager: EnvironmentManager):
    """Returns health status of all collectors."""
    summary = {}
    for name, collector in manager.collectors.items():
        summary[name] = collector.health.__dict__
    return summary
