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
import sqlite3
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
    """Persistent memory system for context-aware commands, backed by the central SQL repository."""

    _instance: Optional["JarvisMemory"] = None
    _instance_lock = threading.Lock()
    DB_PATH = "logs/veronica.db"

    def __init__(self):
        self.last_command = ""
        self.last_app = ""
        self.last_song = ""
        self.last_platform = "youtube"
        self.last_browser = "chrome"
        # Usage tracking for Rate Limiting
        self.daily_requests = 0
        self.daily_tokens = 0
        from utilities.day_boundary import DayBoundaryManager
        self.last_reset_date = DayBoundaryManager.get_current_productivity_day()
        # Behavior tracking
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

    @classmethod
    def get_instance(cls) -> "JarvisMemory":
        """Return the process-wide shared memory instance.

        Multiple JarvisMemory objects over the same SQLite row clobber each
        other's in-memory state on save (last-writer-wins), so all subsystems
        should share one instance via this accessor.
        """
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _get_connection(self):
        os.makedirs(os.path.dirname(self.DB_PATH) or ".", exist_ok=True)
        conn = sqlite3.connect(self.DB_PATH, timeout=30.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
        except sqlite3.Error as e:
            logging.debug(f"SQLite PRAGMA setup warning: {e}")
        conn.execute("CREATE TABLE IF NOT EXISTS veronica_personality (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at REAL NOT NULL);")
        return conn

    def load_memory(self):
        """Loads memory state directly from the veronica_personality SQL table."""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM veronica_personality WHERE key = ?;", ("jarvis_memory",))
            row = cursor.fetchone()
            conn.close()

            if row:
                data = json.loads(row[0])
                self.last_command = data.get("last_command", "")
                self.last_app = data.get("last_app", "")
                self.last_song = data.get("last_song", "")
                self.last_platform = data.get("last_platform", "youtube")
                self.last_browser = data.get("last_browser", "chrome")
                self.daily_requests = data.get("daily_requests", 0)
                self.daily_tokens = data.get("daily_tokens", 0)
                from utilities.day_boundary import DayBoundaryManager
                self.last_reset_date = data.get("last_reset_date", DayBoundaryManager.get_current_productivity_day())
                self.is_playing = True # Track intended playback state
                self.day_start_time = data.get("day_start_time", "")
                self.day_end_time = data.get("day_end_time", "")
                self.last_active_date = data.get("last_active_date", "")
                self.base_start_time = data.get("base_start_time", "14:00")
                self.base_sleep_time = data.get("base_sleep_time", "00:00")
                self.music_preferences = data.get("music_preferences", {})
                self.browser_usage = data.get("browser_usage", {})
                self.app_usage = data.get("app_usage", {})
                self.command_frequency = data.get("command_frequency", {})
                self.youtube_seen_videos = data.get("youtube_seen_videos", [])
                self.youtube_channels    = data.get("youtube_channels", [])
                self.last_youtube_check  = data.get("last_youtube_check", "")
                self.last_briefing_date  = data.get("last_briefing_date", "")
                self.tasks               = data.get("tasks", [])
            else:
                self.save_memory() 
        except Exception as e:
            logging.error(f"SQL memory load failed (Resetting): {e}")
            self.save_memory()

    def save_memory(self):
        """Saves current memory state directly into the veronica_personality SQL table."""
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
                "day_start_time": self.day_start_time,
                "day_end_time": self.day_end_time,
                "last_active_date": self.last_active_date,
                "base_start_time": self.base_start_time,
                "base_sleep_time": self.base_sleep_time,
                "music_preferences": self.music_preferences,
                "browser_usage": self.browser_usage,
                "app_usage": self.app_usage,
                "command_frequency": self.command_frequency,
                "youtube_seen_videos":  self.youtube_seen_videos,
                "youtube_channels":     self.youtube_channels,
                "last_youtube_check":   self.last_youtube_check,
                "last_briefing_date":   self.last_briefing_date,
                "tasks":                self.tasks,
            }
            conn = self._get_connection()
            conn.execute(
                "INSERT OR REPLACE INTO veronica_personality (key, value, updated_at) VALUES (?, ?, ?);",
                ("jarvis_memory", json.dumps(data), time.time())
            )
            conn.commit()
            conn.close()

            # Clean up the legacy JSON file to guarantee ONE SQLite truth
            legacy_file = "logs/memory.json"
            if os.path.exists(legacy_file):
                try:
                    os.remove(legacy_file)
                except Exception:
                    pass
        except Exception as e:
            logging.error(f"SQL memory save failed: {e}")
