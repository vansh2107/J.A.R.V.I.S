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
from utilities.colors import Colors
from modules.action_context import action_ctx, ActionType, PendingAction

class JarvisMemory:
    """# NEW: Persistent memory system for context-aware commands."""
    MEMORY_FILE = "logs/memory.json"

    def __init__(self):
        self.last_command = ""
        self.last_app = ""
        self.last_song = ""
        self.last_platform = "youtube"
        self.last_browser = "chrome"
        # Usage tracking for Rate Limiting
        self.daily_requests = 0
        self.daily_tokens = 0
        self.last_reset_date = datetime.now().strftime("%Y-%m-%d")
        # NEW: Behavior tracking
        self.day_start_time = ""
        self.day_end_time = ""
        self.last_active_date = ""
        self.base_start_time = "14:00"
        self.base_sleep_time = "00:00"
        self.music_preferences = {}
        self.browser_usage = {}
        self.app_usage = {}
        self.command_frequency = {}
        # YouTube subscription tracking
        self.youtube_seen_videos: list = []   # video IDs already shown
        self.youtube_channels: list = []      # channel IDs to monitor
        self.last_youtube_check: str = ""     # ISO timestamp of last RSS check
        self.last_briefing_date: str = ""     # date briefing last ran (YYYY-MM-DD)
        # Task reminder system
        self.tasks: list = []                 # persistent daily task list
        self.load_memory()

    def load_memory(self):
        """# NEW: Loads memory from JSON file or creates default."""
        try:
            if os.path.exists(self.MEMORY_FILE):
                with open(self.MEMORY_FILE, 'r') as f:
                    data = json.load(f)
                    self.last_command = data.get("last_command", "")
                    self.last_app = data.get("last_app", "")
                    self.last_song = data.get("last_song", "")
                    self.last_platform = data.get("last_platform", "youtube")
                    self.last_browser = data.get("last_browser", "chrome")
                    self.daily_requests = data.get("daily_requests", 0)
                    self.daily_tokens = data.get("daily_tokens", 0)
                    self.last_reset_date = data.get("last_reset_date", datetime.now().strftime("%Y-%m-%d"))
                    self.is_playing = True # NEW: Track intended playback state
                    # NEW: Behavior tracking
                    self.day_start_time = data.get("day_start_time", "")
                    self.day_end_time = data.get("day_end_time", "")
                    self.last_active_date = data.get("last_active_date", "")
                    self.base_start_time = data.get("base_start_time", "14:00")
                    self.base_sleep_time = data.get("base_sleep_time", "00:00")
                    self.music_preferences = data.get("music_preferences", {})
                    self.browser_usage = data.get("browser_usage", {})
                    self.app_usage = data.get("app_usage", {})
                    self.command_frequency = data.get("command_frequency", {})
                    # YouTube subscription tracking
                    self.youtube_seen_videos = data.get("youtube_seen_videos", [])
                    self.youtube_channels    = data.get("youtube_channels", [])
                    self.last_youtube_check  = data.get("last_youtube_check", "")
                    self.last_briefing_date  = data.get("last_briefing_date", "")
                    # Task reminder system
                    self.tasks               = data.get("tasks", [])
            else:
                self.save_memory() 
        except Exception as e:
            logging.error(f"Memory load failed (Resetting): {e}")
            self.save_memory()

    def save_memory(self):
        """# NEW: Saves current memory to JSON file."""
        try:
            data = {
                "last_command": self.last_command,
                "last_app": self.last_app,
                "last_song": self.last_song,
                "last_platform": self.last_platform,
                "last_browser": self.last_browser,
                "daily_requests": self.daily_requests,
                "daily_tokens": self.daily_tokens,
                "last_reset_date": self.last_reset_date,
                # NEW: Behavior tracking
                "day_start_time": self.day_start_time,
                "day_end_time": self.day_end_time,
                "last_active_date": self.last_active_date,
                "base_start_time": self.base_start_time,
                "base_sleep_time": self.base_sleep_time,
                "music_preferences": self.music_preferences,
                "browser_usage": self.browser_usage,
                "app_usage": self.app_usage,
                "command_frequency": self.command_frequency,
                # YouTube subscription tracking
                "youtube_seen_videos":  self.youtube_seen_videos,
                "youtube_channels":     self.youtube_channels,
                "last_youtube_check":   self.last_youtube_check,
                "last_briefing_date":   self.last_briefing_date,
                # Task reminder system
                "tasks":                self.tasks,
            }
            with open(self.MEMORY_FILE, 'w') as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            logging.error(f"Memory save failed: {e}")
