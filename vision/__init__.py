"""
VISION - Smart desktop automation agent with live screen monitoring.
"""

from vision.agent import VisionAgent
from vision.config import Config
from vision.monitor import ScreenMonitor

__version__ = "1.0.0"
__all__ = ["VisionAgent", "Config", "ScreenMonitor"]
