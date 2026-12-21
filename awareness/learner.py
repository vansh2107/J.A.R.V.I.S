import os
import json
import time
import re
import sys
import logging
import requests
import urllib.parse
import subprocess
import threading
import datetime
from datetime import datetime, timedelta
import psutil
import pygetwindow as gw
import pyautogui
import pyperclip
import win32gui
from typing import Optional, Dict, Any, List, Tuple
import itertools
from collections import Counter
from utilities.colors import Colors
from modules.action_context import action_ctx, ActionType, PendingAction
from utilities.logger import JarvisLogger

from memory.persistent_memory import JarvisMemory

class JarvisLearner:
    """# NEW: Simple rule-based learning to improve JARVIS defaults."""
    
    @staticmethod
    def update_preferences_from_logs(memory: JarvisMemory, output: Optional[Any] = None):
        """# NEW: Analyzes logs to detect usage patterns and update memory preferences."""
        from core.output import NullOutputSink

        sink = output if output is not None else NullOutputSink()
        try:
            if not os.path.exists(JarvisLogger.LOG_FILE): return
            
            with open(JarvisLogger.LOG_FILE, 'r') as f:
                logs = json.load(f)
            
            if len(logs) < 5: return # Need some history

            # Rule 1: Consecutive Browser Usage (5+ times)
            last_browsers = [log.get("browser") for log in logs[-5:] if log.get("browser")]
            if len(last_browsers) == 5 and len(set(last_browsers)) == 1:
                new_pref = last_browsers[0]
                if memory.last_browser != new_pref:
                    sink.say(f"Learning: Setting preferred browser to {new_pref.capitalize()}", Colors.YELLOW)
                    memory.last_browser = new_pref
                    memory.save_memory()

            # Rule 2: Most Used Platform (Frequency based)
            platforms = [log.get("platform") for log in logs if log.get("platform")]
            if platforms:
                most_common = Counter(platforms).most_common(1)[0][0]
                if memory.last_platform != most_common:
                    sink.say(f"Learning: Adapting preferred platform to {most_common.capitalize()}", Colors.YELLOW)
                    memory.last_platform = most_common
                    memory.save_memory()
                    
        except Exception as e:
            logging.debug(f"Learning failed: {e}")
