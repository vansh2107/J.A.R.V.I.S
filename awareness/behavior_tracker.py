from memory.persistent_memory import JarvisMemory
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

class BehaviorTracker:
    """# NEW: Tracks user behavior patterns and provides contextual responses."""
    
    # Logout phrases for end-of-day detection
    LOGOUT_PHRASES = [
        "logging out for the day",
        "log out for the day",
        "goodnight jarvis",
        "good night jarvis",
        "shutting down for the day",
        "goodbye for the day",
        "see you tomorrow"
    ]
    
    # A new "logical day" starts at this hour (24h). Before this hour,
    # midnight runs (e.g. 00:07) are still considered part of the previous day.
    DAY_START_HOUR = 8

    @staticmethod
    def get_today_date() -> str:
        """Get the logical date in YYYY-MM-DD format.
        
        Days are counted from DayBoundaryManager.DAY_START_HOUR (08:00) onward.
        Running JARVIS at 00:07 still belongs to the previous calendar day.
        """
        from utilities.day_boundary import DayBoundaryManager
        return DayBoundaryManager.get_current_productivity_day()
    
    @staticmethod
    def format_time_now() -> str:
        """Get current time in HH:MM format."""
        return datetime.now().strftime("%H:%M")
    
    @staticmethod
    def time_to_minutes(time_str: str) -> int:
        """Convert 'HH:MM' string to total minutes from midnight."""
        try:
            h, m = map(int, time_str.split(":"))
            return h * 60 + m
        except:
            return 0
    
    @staticmethod
    def current_time_in_minutes() -> int:
        """Get current time as minutes from midnight."""
        now = datetime.now()
        return now.hour * 60 + now.minute
    
    @staticmethod
    def is_logout_command(user_input: str) -> bool:
        """Check if user input is a logout phrase."""
        return any(phrase in user_input.lower() for phrase in BehaviorTracker.LOGOUT_PHRASES)
    
    @staticmethod
    def handle_daily_start(memory: JarvisMemory):
        """Handle first launch of the day - analyze start time and show insights."""
        today = BehaviorTracker.get_today_date()
        
        # Check if already logged today
        if memory.last_active_date == today:
            return  # Not first launch - do nothing
        
        # Capture last logout time BEFORE resetting it
        last_logout_time = memory.day_end_time  # e.g. "23:45" or ""

        # First launch of the day
        memory.day_start_time = BehaviorTracker.format_time_now()
        memory.last_active_date = today
        memory.day_end_time = ""  # Reset previous day's end time
        memory.save_memory()
        
        # Analyze start time
        BehaviorTracker.start_time_analysis(memory)
        
        # Show daily insight (pass last logout so sleep duration can be shown)
        BehaviorTracker.daily_insight(memory, last_logout_time=last_logout_time)
    
    @staticmethod
    def _sink(output=None):
        if output is not None:
            return output
        from core.output import NullOutputSink
        return NullOutputSink()

    @staticmethod
    def start_time_analysis(memory: JarvisMemory, output=None):
        """Analyze if user started early, late, or on time."""
        sink = BehaviorTracker._sink(output)
        base = BehaviorTracker.time_to_minutes(memory.base_start_time)
        now = BehaviorTracker.current_time_in_minutes()
        diff = now - base  # positive = late, negative = early
        
        lower_bound = base - 60  # 1 hour early
        upper_bound = base + 60  # 1 hour late
        
        if now < lower_bound:
            sink.say("Boss, you're too early. The system wasn't expecting you yet.", Colors.YELLOW)
        elif now > upper_bound:
            sink.say("Boss, you're too late. Quite a delayed entrance.", Colors.YELLOW)
        elif diff < 0:
            sink.say(f"You are {abs(diff)} minutes early today, Boss. Punctual, almost.", Colors.CYAN)
        elif diff > 0:
            sink.say(f"You are {diff} minutes late today, Boss. Noted.", Colors.CYAN)
        else:
            sink.say("Right on time, Boss. That's new.", Colors.GREEN)
    
    @staticmethod
    def handle_daily_end(memory: JarvisMemory, output=None):
        """Handle end-of-day logout - analyze sleep time."""
        sink = BehaviorTracker._sink(output)
        today = BehaviorTracker.get_today_date()
        
        # Prevent overwriting if already logged out today
        if memory.day_end_time and memory.last_active_date == today:
            sink.say("Already logged your exit for today, Boss.", Colors.YELLOW)
            return
        
        memory.day_end_time = BehaviorTracker.format_time_now()
        memory.save_memory()
        
        # Analyze sleep time
        BehaviorTracker.sleep_time_analysis(memory, output=sink)
    
    @staticmethod
    def sleep_time_analysis(memory: JarvisMemory, output=None):
        """Analyze if user is logging out early, late, or on time."""
        sink = BehaviorTracker._sink(output)
        base = BehaviorTracker.time_to_minutes(memory.base_sleep_time)
        now = BehaviorTracker.current_time_in_minutes()
        
        # Handle midnight crossover (treat times before 6 AM as "past midnight")
        if now < 360:  # before 6:00 AM
            now_adjusted = now + 1440  # treat as next-day minutes
        else:
            now_adjusted = now
        
        base_adjusted = base if base >= 360 else base + 1440
        
        diff = now_adjusted - base_adjusted  # positive = late, negative = early
        
        if now_adjusted >= base_adjusted + 30:  # 30+ minutes late
            sink.say(f"Boss, it is very late. You are {diff} minutes past your sleep time. You should rest now.", Colors.RED)
        elif diff > 0:
            sink.say(f"You are {diff} minutes late for sleep, Boss. Don't make a habit of it.", Colors.YELLOW)
        elif diff < 0:
            sink.say(f"You are {abs(diff)} minutes early for sleep, Boss. Unusual.", Colors.CYAN)
        else:
            sink.say("Right on schedule for sleep, Boss.", Colors.GREEN)

    @staticmethod
    def _increment(store: dict, key: str, memory: JarvisMemory) -> None:
        """Increment a counter in a dict and persist memory."""
        store[key] = store.get(key, 0) + 1
        memory.save_memory()

    @staticmethod
    def track_song(memory: JarvisMemory, song_name: str):
        """Track song play count."""
        BehaviorTracker._increment(memory.music_preferences, song_name, memory)

    @staticmethod
    def track_browser(memory: JarvisMemory, browser_name: str):
        """Track browser usage count."""
        BehaviorTracker._increment(memory.browser_usage, browser_name, memory)

    @staticmethod
    def track_app(memory: JarvisMemory, app_name: str):
        """Track app usage count."""
        BehaviorTracker._increment(memory.app_usage, app_name, memory)

    @staticmethod
    def track_command(memory: JarvisMemory, command: str):
        """Track command frequency."""
        BehaviorTracker._increment(memory.command_frequency, command, memory)
    
    @staticmethod
    def get_favourite_song(memory: JarvisMemory) -> Optional[str]:
        """Get most played song."""
        if not memory.music_preferences:
            return None
        return max(memory.music_preferences, key=memory.music_preferences.get)
    
    @staticmethod
    def get_preferred_browser(memory: JarvisMemory) -> Optional[str]:
        """Get most used browser."""
        if not memory.browser_usage:
            return None
        return max(memory.browser_usage, key=memory.browser_usage.get)
    
    @staticmethod
    def music_response(memory: JarvisMemory, song_name: str) -> str:
        """Generate contextual response for music playback."""
        favourite = BehaviorTracker.get_favourite_song(memory)
        if favourite and song_name.lower() == favourite.lower():
            return f"Playing your favourite, '{song_name}'. Good choice, Boss."
        return f"Playing '{song_name}', Boss."
    
    @staticmethod
    def browser_response(memory: JarvisMemory, browser: str) -> str:
        """Generate contextual response for browser opening."""
        preferred = BehaviorTracker.get_preferred_browser(memory)
        if preferred and browser.lower() == preferred.lower():
            return f"Opening {browser.capitalize()} — your preferred browser, Boss."
        return f"Opening {browser.capitalize()}, Boss."
    
    @staticmethod
    def daily_insight(memory: JarvisMemory, last_logout_time: str = "", output=None):
        """Show daily insight on first launch."""
        sink = BehaviorTracker._sink(output)
        favourite_song = BehaviorTracker.get_favourite_song(memory)
        preferred_browser = BehaviorTracker.get_preferred_browser(memory)
        song_count = sum(memory.music_preferences.values())
        
        insights = []
        
        if preferred_browser:
            insights.append(f"you primarily use {preferred_browser.capitalize()}")
        if song_count > 0:
            insights.append(f"you've played {song_count} songs in total")
        if favourite_song:
            insights.append(f"'{favourite_song}' is your most played track")
        
        # Calculate sleep duration: last_logout_time → current login time
        sleep_str = ""
        try:
            if last_logout_time and memory.day_start_time:
                from datetime import datetime, timedelta
                fmt = "%H:%M"
                logout_t = datetime.strptime(last_logout_time, fmt)
                login_t  = datetime.strptime(memory.day_start_time, fmt)
                # If login is earlier on the clock than logout, it crossed midnight
                if login_t <= logout_t:
                    login_t += timedelta(days=1)
                delta = login_t - logout_t
                total_mins = int(delta.total_seconds() // 60)
                slept_hrs  = total_mins // 60
                slept_mins = total_mins % 60
                if slept_hrs > 0 and slept_mins > 0:
                    sleep_str = f"you slept {slept_hrs} hr{'s' if slept_hrs != 1 else ''} and {slept_mins} min{'s' if slept_mins != 1 else ''}"
                elif slept_hrs > 0:
                    sleep_str = f"you slept {slept_hrs} hr{'s' if slept_hrs != 1 else ''}"
                elif slept_mins > 0:
                    sleep_str = f"you slept {slept_mins} min{'s' if slept_mins != 1 else ''}"
        except Exception:
            pass

        if sleep_str:
            insights.insert(0, sleep_str)

        if insights:
            summary = ", ".join(insights)
            sink.say(f"For context, Sir — {summary}.", Colors.CYAN)
    
    @staticmethod
    def late_night_check(memory: JarvisMemory, output=None):
        """Check if user is still active past midnight and warn them."""
        sink = BehaviorTracker._sink(output)
        now = BehaviorTracker.current_time_in_minutes()
        
        # After 00:30 (30 mins past midnight) and before 06:00
        if 30 <= now <= 360:
            end_already_logged = bool(memory.day_end_time)
            if not end_already_logged:
                sink.say("Boss, it's past midnight and you're still here. You should sleep.", Colors.RED)
