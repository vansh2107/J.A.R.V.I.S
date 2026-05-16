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
from awareness.behavior_tracker import BehaviorTracker

class TaskReminder:
    """Persistent daily task reminder system.

    Tasks are stored directly in memory.json under the "tasks" key.
    No separate database, no duplicate persistence layer.

    Each task:
        {
            "id": int,
            "text": str,
            "date": "YYYY-MM-DD",
            "completed": bool,
            "created_at": "YYYY-MM-DD HH:MM:SS"
        }

    Rollover: incomplete tasks from past dates are automatically included
    when fetching pending tasks — no duplication, no separate rollover job.
    """

    # ── Date parsing ──────────────────────────────────────────────────────────

    @staticmethod
    def parse_date(raw: str) -> Optional[str]:
        """Parse a date string into YYYY-MM-DD.

        Supports:
            "today"       → today's logical date
            "tomorrow"    → tomorrow's logical date
            "DD-MM-YYYY"  → normalized to YYYY-MM-DD

        Returns None on failure.
        """
        raw = raw.strip().lower()
        today = datetime.strptime(BehaviorTracker.get_today_date(), "%Y-%m-%d").date()

        if raw == "today":
            return today.strftime("%Y-%m-%d")
        if raw == "tomorrow":
            from datetime import timedelta
            return (today + timedelta(days=1)).strftime("%Y-%m-%d")

        # Try DD-MM-YYYY
        try:
            parts = raw.replace("/", "-").split("-")
            if len(parts) == 3 and len(parts[2]) == 4:
                # DD-MM-YYYY
                d, m, y = int(parts[0]), int(parts[1]), int(parts[2])
                return datetime(y, m, d).strftime("%Y-%m-%d")
        except Exception:
            pass

        # Try YYYY-MM-DD (already normalized)
        try:
            datetime.strptime(raw, "%Y-%m-%d")
            return raw
        except Exception:
            pass

        return None

    @staticmethod
    def _next_id(memory: "JarvisMemory") -> int:
        """Generate next task ID (max existing + 1)."""
        if not memory.tasks:
            return 1
        return max(t.get("id", 0) for t in memory.tasks) + 1

    # ── CRUD ──────────────────────────────────────────────────────────────────

    @staticmethod
    def add_tasks(memory: "JarvisMemory", texts: list, date_str: str) -> int:
        """Add multiple tasks for a given date. Returns count added."""
        count = 0
        for text in texts:
            text = text.strip()
            if not text:
                continue
            task = {
                "id":         TaskReminder._next_id(memory),
                "text":       text,
                "date":       date_str,
                "completed":  False,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            memory.tasks.append(task)
            count += 1
        memory.save_memory()
        return count

    @staticmethod
    def get_pending_tasks(memory: "JarvisMemory") -> list:
        """Return all incomplete tasks for today or earlier, sorted oldest-first.

        Rollover is implicit: any task with date <= today that is not completed
        is included. No duplication, no separate rollover job.
        """
        today = BehaviorTracker.get_today_date()
        pending = [
            t for t in memory.tasks
            if not t.get("completed", False) and t.get("date", "9999-99-99") <= today
        ]
        # Sort: oldest date first, then by id within same date
        pending.sort(key=lambda t: (t.get("date", ""), t.get("id", 0)))
        return pending

    @staticmethod
    def complete_task_by_index(memory: "JarvisMemory", display_index: int) -> Optional[dict]:
        """Mark a pending task as completed by its 1-based display index.

        display_index maps to get_pending_tasks() order.
        Returns the task dict if found, None otherwise.
        """
        pending = TaskReminder.get_pending_tasks(memory)
        idx = display_index - 1  # convert to 0-based
        if idx < 0 or idx >= len(pending):
            return None
        task = pending[idx]
        # Find and update in the master list
        for t in memory.tasks:
            if t.get("id") == task.get("id"):
                t["completed"] = True
                break
        memory.save_memory()
        return task

    @staticmethod
    def delete_task_by_id(memory: "JarvisMemory", task_id: int) -> bool:
        """Permanently remove a task by its ID. Returns True if removed."""
        before = len(memory.tasks)
        memory.tasks = [t for t in memory.tasks if t.get("id") != task_id]
        if len(memory.tasks) < before:
            memory.save_memory()
            return True
        return False

    # ── Announcement ─────────────────────────────────────────────────────────

    @staticmethod
    def announce_pending_tasks(memory: "JarvisMemory"):
        """Announce pending tasks for today. Silent if none."""
        pending = TaskReminder.get_pending_tasks(memory)
        if not pending:
            return  # stay silent — no tasks

        from jarvis import jarvis_say

        count = len(pending)
        label = "task" if count == 1 else "tasks"
        jarvis_say(f"Boss, you have {count} pending {label} today:", Colors.CYAN)
        for i, task in enumerate(pending, start=1):
            # Show overdue marker for tasks from previous days
            today = BehaviorTracker.get_today_date()
            overdue = task.get("date", today) < today
            marker = f"{Colors.ORANGE}[overdue]{Colors.END} " if overdue else ""
            print(f"  {Colors.YELLOW}{i}.{Colors.END} {marker}{task['text']}")
        print()
