import os
import difflib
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

class LocalAppCache:
    """Scans Start Menu + Program Files once at startup and provides fuzzy app lookup."""

    # Common name → real executable stem mappings
    APP_ALIASES = {
        "word":         "winword",
        "excel":        "excel",
        "powerpoint":   "powerpnt",
        "outlook":      "outlook",
        "onenote":      "onenote",
        "access":       "msaccess",
        "publisher":    "mspub",
        "teams":        "teams",
        "whatsapp":     "whatsapp",
        "telegram":     "telegram",
        "discord":      "discord",
        "slack":        "slack",
        "zoom":         "zoom",
        "spotify":      "spotify",
        "vlc":          "vlc",
        "notepad":      "notepad",
        "notepad++":    "notepad++",
        "vscode":       "code",
        "vs code":      "code",
        "visual studio code": "code",
        "chrome":       "chrome",
        "brave":        "brave",
        "firefox":      "firefox",
        "edge":         "msedge",
        "explorer":     "explorer",
        "calculator":   "calc",
        "paint":        "mspaint",
        "task manager": "taskmgr",
        "control panel":"control",
        "settings":     "ms-settings",
        "steam":        "steam",
        "obs":          "obs64",
        "postman":      "postman",
        "figma":        "figma",
        "notion":       "notion",
        "pycharm":      "pycharm64",
        "intellij":     "idea64",
        "android studio": "studio64",
        "git bash":     "git-bash",
        "winrar":       "winrar",
        "7zip":         "7zfm",
        "7-zip":        "7zfm",
    }

    # Populated once at startup
    _cache: Dict[str, str] = {}   # stem_lower → full_path
    _built = False

    @classmethod
    def build(cls):
        """Scan Start Menu + Program Files and populate the cache. Call once at startup."""
        if cls._built:
            return
        logging.debug("LocalAppCache: scanning installed apps...")
        scan_paths = [
            os.path.expandvars(r"%ProgramFiles%"),
            os.path.expandvars(r"%ProgramFiles(x86)%"),
            os.path.expandvars(r"%AppData%\Microsoft\Windows\Start Menu\Programs"),
            os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs"),
            os.path.expandvars(r"%LocalAppData%\Programs"),
            os.path.expandvars(r"%LocalAppData%\Microsoft\WindowsApps"),
        ]
        found = 0
        for base in scan_paths:
            if not os.path.isdir(base):
                continue
            try:
                for root, dirs, files in os.walk(base):
                    # Skip deep vendor/resource dirs to keep scan fast
                    dirs[:] = [d for d in dirs if d.lower() not in
                                ("resources", "locales", "assets", "cache", "logs",
                                 "crashpad", "swiftshader", "extensions")]
                    for f in files:
                        if f.lower().endswith((".exe", ".lnk")):
                            stem = os.path.splitext(f)[0].lower()
                            full = os.path.join(root, f)
                            if stem not in cls._cache:   # first hit wins
                                cls._cache[stem] = full
                                found += 1
            except Exception:
                continue
        cls._built = True
        logging.debug(f"LocalAppCache: indexed {found} entries.")

    @classmethod
    def find(cls, query: str) -> Optional[str]:
        """
        Return the full path for a query, or None.
        Resolution order:
          1. Alias map  (word → winword)
          2. Exact stem match
          3. Strict fuzzy match (cutoff 0.85 + substring guard)
        """
        if not cls._built:
            cls.build()

        q = query.lower().strip()

        # 1. Alias normalisation
        q = cls.APP_ALIASES.get(q, q)

        # 2. Exact match
        if q in cls._cache:
            return cls._cache[q]

        # 3. Strict fuzzy match — high cutoff + substring guard
        #    Prevents garbage matches like "clock" → "codeblocks"
        matches = difflib.get_close_matches(q, cls._cache.keys(), n=1, cutoff=0.85)
        if matches:
            match = matches[0]
            # Extra safety: one must be a substring of the other
            if q in match or match in q:
                return cls._cache[match]

        return None
