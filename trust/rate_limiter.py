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

# Process-wide registry so all consumers (intent_router, search_api, chat_manager)
# resolve the same instance that was created in jarvis.py at startup.
_ACTIVE_RATE_LIMITER: Optional["RateLimiter"] = None


def set_rate_limiter(limiter: Optional["RateLimiter"]) -> None:
    global _ACTIVE_RATE_LIMITER
    _ACTIVE_RATE_LIMITER = limiter


def get_rate_limiter() -> Optional["RateLimiter"]:
    return _ACTIVE_RATE_LIMITER


class RateLimiter:
    """Tracks and enforces Groq Free Plan limits (RPM-30, RPD-1k, TPM-12k, TPD-100k)."""
    
    def __init__(self, memory: JarvisMemory):
        self.memory = memory
        self.minute_requests = [] # List of (timestamp)
        self.minute_tokens = [] # List of (timestamp, token_count)
        
    def check_limit(self, estimated_tokens: int = 500) -> Tuple[bool, str]:
        now = time.time()
        from utilities.day_boundary import DayBoundaryManager
        today = DayBoundaryManager.get_current_productivity_day()
        
        # Reset daily counts if it's a new day
        if self.memory.last_reset_date != today:
            self.memory.daily_requests = 0
            self.memory.daily_tokens = 0
            self.memory.last_reset_date = today
            self.memory.save_memory()

        # Clean old minute entries
        self.minute_requests = [t for t in self.minute_requests if now - t < 60]
        self.minute_tokens = [t for t in self.minute_tokens if now - t[0] < 60]
        
        # 1. RPM Check (30)
        if len(self.minute_requests) >= 30:
            return False, "RPM Limit reached (30 requests/min)."
            
        # 2. TPM Check (12k)
        current_minute_tokens = sum(t[1] for t in self.minute_tokens)
        if current_minute_tokens + estimated_tokens > 12000:
            return False, f"TPM Limit reached ({current_minute_tokens}/12k tokens/min)."
            
        # 3. RPD Check (1k)
        if self.memory.daily_requests >= 1000:
            return False, "RPD Limit reached (1k requests/day)."
            
        # 4. TPD Check (100k)
        if self.memory.daily_tokens >= 100000:
            return False, "TPD Limit reached (100k tokens/day)."
            
        return True, ""

    def record_usage(self, token_count: int):
        now = time.time()
        self.minute_requests.append(now)
        self.minute_tokens.append((now, token_count))
        
        self.memory.daily_requests += 1
        self.memory.daily_tokens += token_count
        self.memory.save_memory()
