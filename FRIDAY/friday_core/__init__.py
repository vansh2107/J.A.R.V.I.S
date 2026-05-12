"""
friday_core/ — FRIDAY Mobile Execution Subsystem

FRIDAY handles all phone-related commands routed from JARVIS.
Commands prefixed with "friday " are intercepted at Layer -0 in
jarvis.py and dispatched here — identical pattern to the VISION subsystem.

Architecture:
    FridayAgent          ← top-level interface (used by jarvis.py)
    WebSocketServer      ← async FastAPI server, manages device connections
    CommandRouter        ← maps natural-language intents → structured actions
    DeviceRegistry       ← tracks connected Android devices
    Protocol             ← shared JSON message schema

Note: The Python package is named friday_core/ (not friday/) to avoid a
Windows filesystem collision with the FRIDAY/ Flutter app folder.
"""

from friday_core.agent import FridayAgent

__all__ = ["FridayAgent"]
