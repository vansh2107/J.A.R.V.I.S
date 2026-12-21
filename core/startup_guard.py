"""
core/startup_guard.py - Startup Speech Guard

Patches the global jarvis_say() and speak() functions in jarvis.py
to enforce the speech lock during startup. Any system that calls
jarvis_say() before boot completes will have its output deferred
rather than firing immediately.

This is the minimal, non-invasive fix for the race conditions:
  - BehaviorTracker.handle_daily_start() fires jarvis_say() in __init__
  - persistent_memory.on_startup() fires jarvis_say() from a daemon thread
  - proactive_intelligence fires jarvis_say() from a daemon thread
  - context_engine alert callbacks fire jarvis_say() from background threads

How it works:
  1. install_guard() is called at the very top of JarvisEngine.__init__
  2. It wraps jarvis_say() with a version that checks boot state
  3. During boot: output is deferred to startup_orchestrator's queue
  4. After boot: original jarvis_say() is restored (zero overhead)

Does NOT:
  - Replace the speech queue
  - Modify the TTS system
  - Break any existing functionality
  - Affect post-boot behavior
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional


# Priority mapping for deferred messages based on caller context
_PRIORITY_MAP = {
    "BatteryLow":       1,
    "BatteryCritical":  1,
    "error":            1,
    "critical":         1,
    "warning":          2,
    "task":             3,
    "briefing":         3,
    "greeting":         2,
    "resume":           4,
    "suggestion":       5,
    "habit":            5,
    "proactive":        5,
    "notification":     4,
}

_original_jarvis_say: Optional[Callable] = None
_guard_active = False
_guard_lock   = threading.Lock()


def _infer_priority(text: str, color: str) -> int:
    """Infer deferred message priority from content."""
    text_lower = text.lower()
    for keyword, priority in _PRIORITY_MAP.items():
        if keyword in text_lower:
            return priority
    return 5  # default: low priority


def _guarded_jarvis_say(text: str, color: str = "", voice: str = "male") -> None:
    """
    Replacement for jarvis_say() during startup.
    Defers output to startup_orchestrator instead of speaking immediately.
    """
    from core.startup_orchestrator import startup_orchestrator

    if startup_orchestrator.is_boot_complete():
        # Boot done — use original function directly
        if _original_jarvis_say:
            _original_jarvis_say(text, color, voice)
        return

    # Determine caller for logging
    import traceback
    frames = traceback.extract_stack()
    caller = "unknown"
    for frame in reversed(frames[:-1]):
        name = frame.name
        if name not in ("_guarded_jarvis_say", "jarvis_say", "<module>"):
            caller = name
            break

    priority = _infer_priority(text, color)

    # Critical messages (battery, errors) still go through immediately
    # even during boot — they are too important to defer
    if priority <= 1:
        if _original_jarvis_say:
            _original_jarvis_say(text, color, voice)
        return

    # Defer everything else
    startup_orchestrator.defer_output(
        text=text,
        color=color,
        source=caller,
        priority=priority,
    )
    logging.debug(f"StartupGuard: Deferred [{caller}] '{text[:60]}'")


def install_guard() -> None:
    """
    Install the startup speech guard.
    Call this at the very beginning of JarvisEngine.__init__,
    BEFORE any other initialization that might call jarvis_say().
    """
    global _original_jarvis_say, _guard_active

    with _guard_lock:
        if _guard_active:
            return  # already installed

        try:
            import jarvis as _jarvis_module

            # Save original
            _original_jarvis_say = _jarvis_module.jarvis_say

            # Install guard
            _jarvis_module.jarvis_say = _guarded_jarvis_say

            _guard_active = True
            logging.debug("StartupGuard: Speech guard installed.")

        except Exception as exc:
            logging.warning(f"StartupGuard: Could not install guard: {exc}")


def remove_guard() -> None:
    """
    Remove the startup speech guard and restore original jarvis_say().
    Called automatically when startup_orchestrator.run() completes.
    """
    global _original_jarvis_say, _guard_active

    with _guard_lock:
        if not _guard_active:
            return

        try:
            import jarvis as _jarvis_module
            if _original_jarvis_say:
                _jarvis_module.jarvis_say = _original_jarvis_say
                _original_jarvis_say = None

            _guard_active = False
            logging.debug("StartupGuard: Speech guard removed. Original jarvis_say restored.")

        except Exception as exc:
            logging.warning(f"StartupGuard: Could not remove guard: {exc}")
