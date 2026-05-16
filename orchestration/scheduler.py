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

class SchedulerEngine:
    """Creates, deletes, and lists Windows scheduled tasks that invoke jarvis.py --run."""

    # Prefix all task names so they're easy to identify and bulk-manage
    TASK_PREFIX = "JARVIS_"

    # # NEW: Day keyword maps -------------------------------------------------

    # Special multi-day aliases → resolved to schtasks /d values
    SPECIAL_DAYS: Dict[str, str] = {
        "everyday":   "MON,TUE,WED,THU,FRI,SAT,SUN",
        "every day":  "MON,TUE,WED,THU,FRI,SAT,SUN",
        "daily":      "MON,TUE,WED,THU,FRI,SAT,SUN",
        "weekdays":   "MON,TUE,WED,THU,FRI",
        "weekends":   "SAT,SUN",
    }

    # Individual day names → schtasks abbreviations
    DAYS_MAP: Dict[str, str] = {
        "monday":    "MON",
        "tuesday":   "TUE",
        "wednesday": "WED",
        "thursday":  "THU",
        "friday":    "FRI",
        "saturday":  "SAT",
        "sunday":    "SUN",
        "mon": "MON", "tue": "TUE", "wed": "WED",
        "thu": "THU", "fri": "FRI", "sat": "SAT", "sun": "SUN",
    }

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _python_path() -> str:
        """
        Return the venv Python interpreter if running inside the project venv,
        otherwise fall back to the venv path relative to this script's directory.
        This ensures scheduled tasks created at runtime always use the venv.
        """
        import os as _os
        # Prefer the venv Python next to this script
        _script_dir = _os.path.dirname(_os.path.abspath(__file__))
        _venv_python = _os.path.join(_script_dir, ".venv", "Scripts", "python.exe")
        if _os.path.exists(_venv_python):
            return _venv_python
        # Fallback: whatever interpreter is currently running
        return sys.executable

    @staticmethod
    def _script_path() -> str:
        """Return the absolute path of this script."""
        return os.path.abspath(__file__)

    @staticmethod
    def _run_schtasks(args: list) -> Tuple[bool, str]:
        """Run a schtasks command and return (success, output/error)."""
        try:
            result = subprocess.run(
                ["schtasks"] + args,
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                return True, result.stdout.strip()
            return False, (result.stderr or result.stdout).strip()
        except FileNotFoundError:
            return False, "schtasks not found — this feature requires Windows."
        except subprocess.TimeoutExpired:
            return False, "schtasks timed out."
        except Exception as e:
            return False, str(e)

    # # NEW: Day parser -------------------------------------------------------

    @staticmethod
    def _parse_days(text: str) -> Tuple[Optional[str], Optional[str], str]:
        """
        # NEW: Extract day specification from a command string.

        Checks special keywords first (longest match wins to avoid 'every day'
        matching 'day' inside 'everyday'), then individual day names.

        Returns:
            (days_csv, matched_keyword, cleaned_text)
            days_csv        — e.g. "MON,TUE,WED,THU,FRI,SAT,SUN" or None
            matched_keyword — the raw keyword found, e.g. "everyday" or None
            cleaned_text    — original text with the day keyword stripped out
        """
        lower = text.lower()

        # Check special keywords — longest key first to avoid partial matches
        for key in sorted(SchedulerEngine.SPECIAL_DAYS, key=len, reverse=True):
            if key in lower:
                days_csv = SchedulerEngine.SPECIAL_DAYS[key]
                cleaned  = text.replace(key, "").strip()
                # Collapse any double spaces left behind
                while "  " in cleaned:
                    cleaned = cleaned.replace("  ", " ")
                return days_csv, key, cleaned

        # Check individual day names
        days_found = []
        cleaned = text
        for day_name, code in SchedulerEngine.DAYS_MAP.items():
            if day_name in lower and code not in days_found:
                days_found.append(code)
                cleaned = cleaned.replace(day_name, "").strip()

        if days_found:
            return ",".join(days_found), None, cleaned

        return None, None, text  # no day found — caller decides (one-time)

    # ------------------------------------------------------------------ flexible parser

    @staticmethod
    def _parse_schedule_flexible(text: str) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str], Optional[str]]:
        """
        # NEW: Flexible natural language parser for scheduling commands.
        
        Extracts task, day, and time regardless of order or keyword placement.
        Supports multiple sentence structures:
        - "task + day + time"
        - "task + at + day + time"
        - "task + day + at + time"
        - "task + on + day + at + time"
        
        Returns:
            (task_command, days_csv, day_keyword, time_str, cleaned_text)
        """
        
        # Step 1: Extract time (most specific pattern)
        time_patterns = [
            r'\b(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)\b',  # 12:15 PM, 12:15pm, 21:00
            r'\b(\d{1,2}\s*(?:AM|PM|am|pm))\b',          # 9 PM, 9pm
        ]
        
        time_str = None
        time_match = None
        for pattern in time_patterns:
            match = re.search(pattern, text)
            if match:
                time_str = match.group(1).strip()
                time_match = match
                break
        
        if not time_str:
            return None, None, None, None, text
        
        # Remove time from text
        text_without_time = text[:time_match.start()] + text[time_match.end():]
        text_without_time = text_without_time.strip()
        
        # Step 2: Extract day specification (check special keywords first)
        lower = text_without_time.lower()
        days_csv = None
        day_keyword = None
        text_without_day = text_without_time
        
        # Check special keywords (longest first to avoid partial matches)
        for key in sorted(SchedulerEngine.SPECIAL_DAYS, key=len, reverse=True):
            if key in lower:
                days_csv = SchedulerEngine.SPECIAL_DAYS[key]
                day_keyword = key
                # Remove the keyword from text (case-insensitive)
                pattern = re.compile(re.escape(key), re.IGNORECASE)
                text_without_day = pattern.sub('', text_without_day).strip()
                break
        
        # If no special keyword, check individual day names
        if not days_csv:
            days_found = []
            for day_name, code in SchedulerEngine.DAYS_MAP.items():
                if day_name in lower and code not in days_found:
                    days_found.append(code)
                    # Remove day name from text (case-insensitive)
                    pattern = re.compile(r'\b' + re.escape(day_name) + r'\b', re.IGNORECASE)
                    text_without_day = pattern.sub('', text_without_day).strip()
            
            if days_found:
                days_csv = ",".join(days_found)
        
        # Step 3: Remove common prepositions/connectors
        connectors = ['at', 'on', 'for', 'every', 'the']
        for connector in connectors:
            pattern = re.compile(r'\b' + re.escape(connector) + r'\b', re.IGNORECASE)
            text_without_day = pattern.sub('', text_without_day).strip()
        
        # Step 4: Clean up multiple spaces
        task_command = re.sub(r'\s+', ' ', text_without_day).strip()
        
        if not task_command:
            return None, None, None, None, text
        
        return task_command, days_csv, day_keyword, time_str, text

    # ------------------------------------------------------------------ public API

    @staticmethod
    def schedule(task_name: str, time_str: str, command: str,
                 days: Optional[str] = None,
                 day_keyword: Optional[str] = None) -> Tuple[bool, str]:
        """
        # UPDATED: Create a Windows scheduled task — one-time, daily, or weekly.

        Args:
            task_name   : human label, e.g. "evening alarm"
            time_str    : 24-h or 12-h time, e.g. "21:00" or "9:00 PM"
            command     : any valid JARVIS command, e.g. "play lofi hip hop"
            days        : CSV of schtasks day codes, e.g. "MON,TUE,WED,THU,FRI"
                          None → one-time (/sc once)
            day_keyword : the matched keyword ("everyday"/"daily"/etc.) used to
                          choose /sc daily vs /sc weekly

        Returns:
            (success, task_name_used)
        """
        parsed_time = SchedulerEngine._parse_time(time_str)
        if not parsed_time:
            return False, f"Could not parse time '{time_str}'. Use formats like 21:00 or 9:00 PM."

        tn = SchedulerEngine.TASK_PREFIX + task_name.strip().replace(" ", "_")
        python = SchedulerEngine._python_path()
        script = SchedulerEngine._script_path()
        tr     = f'"{python}" "{script}" --run "{command}"'

        # # UPDATED: Choose correct schedule type
        if days is None:
            # One-time task
            sc_args = ["/sc", "once", "/st", parsed_time]

        elif day_keyword in ("everyday", "every day", "daily"):
            # /sc daily — simpler and more reliable than /sc weekly for all-7-days
            sc_args = ["/sc", "daily", "/st", parsed_time]

        else:
            # /sc weekly with specific days (weekdays / weekends / named days)
            sc_args = ["/sc", "weekly", "/d", days, "/st", parsed_time]

        ok, msg = SchedulerEngine._run_schtasks(
            ["/create", "/f", "/tn", tn, "/tr", tr] + sc_args
        )

        if ok:
            logging.debug(f"SchedulerEngine: task '{tn}' created — {sc_args}.")
            return True, tn
        return False, msg

    @staticmethod
    def delete(task_name: str) -> Tuple[bool, str]:
        """# NEW: Delete a JARVIS scheduled task by its human label."""
        tn = SchedulerEngine.TASK_PREFIX + task_name.strip().replace(" ", "_")
        ok, msg = SchedulerEngine._run_schtasks(["/delete", "/tn", tn, "/f"])
        if ok:
            logging.debug(f"SchedulerEngine: task '{tn}' deleted.")
            return True, tn
        return False, msg

    @staticmethod
    def list_tasks() -> list:
        """# NEW: Return all JARVIS-created scheduled tasks as a list of name strings."""
        ok, output = SchedulerEngine._run_schtasks([
            "/query", "/fo", "LIST", "/v"
        ])
        if not ok or not output:
            return []

        tasks = []
        for line in output.splitlines():
            if line.strip().startswith("TaskName:") and SchedulerEngine.TASK_PREFIX in line:
                raw = line.split("TaskName:")[-1].strip()
                # Strip leading backslash added by schtasks
                tasks.append(raw.lstrip("\\"))
        return tasks

    # ------------------------------------------------------------------ time parser

    @staticmethod
    def _parse_time(raw: str) -> Optional[str]:
        """
        # NEW: Normalise a user-supplied time string to HH:MM (24-h).
        Accepts: "21:00", "9:00 PM", "9 PM", "21.00", "9:30pm", "9:30PM"
        """
        # Normalise: uppercase, replace dots, insert space before AM/PM if missing
        raw = raw.strip().upper().replace(".", ":")
        raw = re.sub(r'(\d)(AM|PM)', r'\1 \2', raw)  # "9:30PM" → "9:30 PM"

        formats = [
            "%I:%M %p",   # 9:30 PM
            "%I %p",      # 9 PM
            "%H:%M",      # 21:00
            "%H",         # 21
        ]
        for fmt in formats:
            try:
                t = datetime.strptime(raw, fmt)
                return t.strftime("%H:%M")
            except ValueError:
                continue
        return None
