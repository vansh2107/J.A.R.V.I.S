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

from execution.system_actions import SystemActions
from config import Config

class CommandParser:
    """Extracts clean intent from natural language commands.
    
    Handles:
      - "open whatsapp on chrome" → app=whatsapp, browser=chrome, force_browser=True
      - "play lofi on spotify" → query=lofi, platform=spotify
      - "open github.com" → app=github.com (preserves URLs)
    """
    
    BROWSERS = Config.SUPPORTED_BROWSERS
    PLATFORMS = Config.SUPPORTED_PLATFORMS
    
    @staticmethod
    def parse_open(command: str) -> dict:
        """Parse open/launch/start commands.

        Returns:
            {
                "app":           str,        # cleaned target (name, filename, or URL)
                "browser":       str|None,   # detected browser name
                "force_browser": bool,       # True if user said "in browser / on chrome"
                "skip_files":    bool,       # True if user explicitly wants app/website
                "want_app":      bool,       # True if user said "app" / "application"
            }
        """
        cmd = command.strip()
        cmd_lower = cmd.lower()

        # ── Step 1: Strip leading verb (preserve casing for URLs) ─────────────
        for verb in ("open", "launch", "start"):
            if cmd_lower.startswith(verb + " ") or cmd_lower == verb:
                cmd = cmd[len(verb):].strip()
                cmd_lower = cmd.lower()
                break

        # ── Step 2: Detect browser modifier ───────────────────────────────────
        browser = None
        force_browser = False
        for b in CommandParser.BROWSERS:
            for pattern in (f"on {b}", f"in {b}", f"using {b}", f"with {b}"):
                if pattern in cmd_lower:
                    browser = b
                    force_browser = True
                    cmd_lower = cmd_lower.replace(pattern, "").strip()
                    cmd = cmd.lower().replace(pattern, "").strip()
                    break
            if browser:
                break

        # Bare "in browser" / "on browser" / "online"
        if not force_browser:
            for phrase in ("in browser", "on browser", "on the web", "on web", "online"):
                if phrase in cmd_lower:
                    force_browser = True
                    cmd_lower = cmd_lower.replace(phrase, "").strip()
                    cmd = cmd[:len(cmd_lower)].strip()
                    break

        # "in a new tab" / "in new tab" is how every URL opens anyway: strip it
        # so it never becomes part of the target ("youtube in a new tab").
        _new_tab = re.compile(r"\s+(?:in\s+|on\s+)?(?:a\s+)?(?:new|another|fresh)\s+tab\s*$", re.I)
        cmd = _new_tab.sub("", cmd).strip()
        cmd_lower = cmd.lower()

        # Leading app qualifier ("open app brave", "open the application
        # brave", "open app called brave") must run before the trailing-keyword
        # loop below, which would otherwise eat " app" out of "the app called
        # brave" and leave "the called brave". "app store" is a real name.
        want_app = False
        skip_files = force_browser  # browser flag already implies skip files
        if not re.match(r"^(?:the\s+)?app\s+store\b", cmd_lower):
            leading_app = re.compile(
                r"^(?:the\s+)?(?:app|application)\s+(?:(?:called|named)\s+)?"
            )
            if leading_app.search(cmd_lower):
                cmd_lower = leading_app.sub("", cmd_lower, count=1).strip()
                cmd = leading_app.sub("", cmd, count=1).strip()
                want_app = True
                skip_files = True

        # ── Step 3: Detect explicit app/website keywords ──────────────────────
        # Check multi-word phrases before generic " app" so "web app" is not
        # misclassified as an installed application request.
        for keyword in (" web app", " website", " site",
                        " app", " application", " program", " software"):
            if keyword in cmd_lower:
                # "website" is a WEB modifier. The old code set want_app=True,
                # making "open website crex" take the installed-app path and
                # ultimately search for a nonexistent executable.
                if keyword in (" website", " site", " web app"):
                    force_browser = True
                else:
                    want_app = True
                skip_files = True
                idx = cmd_lower.find(keyword)
                cmd_lower = (cmd_lower[:idx] + cmd_lower[idx + len(keyword):]).strip()
                cmd = (cmd[:idx] + cmd[idx + len(keyword):]).strip()
                break

        # Remove a LEADING target-type qualifier ("open website crex"). The
        # keyword loop above only matches leading-space forms (" crex website"),
        # so this handles the front-position variant and flags the request as
        # WEB — previously "website crex" stayed as the app name and hit the
        # installed-app search ("outside whitelisted boundaries").
        leading_web = re.compile(r"^(?:the\s+|a\s+)?(?:website|site|web\s+app)\s+")
        if leading_web.search(cmd_lower):
            cmd_lower = leading_web.sub("", cmd_lower, count=1).strip()
            cmd = leading_web.sub("", cmd, count=1).strip()
            force_browser = True
            skip_files = True

        # ── Step 4: Clean trailing noise (only if not a URL) ──────────────────
        if not SystemActions.is_url(cmd_lower):
            for noise in ("locally",):
                cmd_lower = cmd_lower.replace(noise, "").strip()
            if cmd_lower.endswith(" on"):
                cmd_lower = cmd_lower[:-3].strip()

        app = cmd_lower.strip()

        # ── Step 5: Browser tab requests ("open 2nd tab", "open new tab") ────
        # Otherwise "2nd tab" is treated as an app name and the launcher
        # searches for an executable that cannot exist.
        tab_action, tab_count = CommandParser.parse_tab(app)

        return {
            "app":           app,
            "browser":       browser,
            "force_browser": force_browser,
            "skip_files":    skip_files,
            "want_app":      want_app,
            "tab_action":    tab_action,
            "tab_count":     tab_count,
        }

    _TAB_ORDINALS = {
        "first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3,
        "fourth": 4, "4th": 4, "fifth": 5, "5th": 5, "sixth": 6, "6th": 6,
        "seventh": 7, "7th": 7, "eighth": 8, "8th": 8, "ninth": 9, "9th": 9,
        "tenth": 10, "10th": 10,
    }
    _TAB_RE = re.compile(
        r"^(?:a\s+|the\s+)?(?:(?P<ord>[a-z0-9]+)\s+)?(?:browser\s+)?tab$"
    )

    @staticmethod
    def parse_tab(target: str) -> tuple:
        """Parse a bare tab target into (action, count).

        "new tab" / "another tab" → ("new", 1)
        "2nd tab" / "tab 3"       → ("switch", N)
        "next tab" / "previous tab" → ("next", 1) / ("prev", 1)
        "close tab"               → ("close", 1)
        Anything else             → (None, 0)
        """
        t = (target or "").strip().lower()
        if not t:
            return None, 0
        # A browser qualifier never changes what a tab command means: "close
        # the tab in brave" is still tab-level (leaving it as the app name
        # "the tab in brave" used to close the whole browser).
        t = re.sub(r"\s+(?:in|on|of)\s+[a-z0-9 ]+$", "", t).strip()
        m = re.match(r"^(?:close\s+)?(?:this\s+|current\s+)?tab$", t)
        if m and t.startswith("close"):
            return "close", 1
        if t in ("next tab", "tab next"):
            return "next", 1
        if t in ("previous tab", "prev tab", "last tab", "tab previous"):
            return "prev", 1
        m = re.match(r"^(?:a\s+|the\s+)?(new|another|fresh|next)\s+(?:browser\s+)?tab$", t)
        if m:
            return ("new" if m.group(1) != "next" else "next"), 1
        # "2nd tab", "tab 2", "second tab"
        m = re.match(r"^(?:(?P<word>[a-z0-9]+)\s+tab|tab\s+(?P<num>\d+))$", t)
        if m:
            token = (m.group("word") or m.group("num") or "").strip()
            if token.isdigit():
                return "switch", int(token)
            if token in CommandParser._TAB_ORDINALS:
                return "switch", CommandParser._TAB_ORDINALS[token]
        return None, 0
    
    @staticmethod
    def parse_play(command: str) -> dict:
        """Parse play commands.
        
        Returns:
            {
                "query": str,         # song/video query
                "platform": str|None, # youtube or spotify
                "browser": str|None   # detected browser
            }
        """
        cmd_lower = command.lower().strip()
        
        # Step 1: Strip "play"
        if cmd_lower.startswith("play"):
            cmd_lower = cmd_lower[4:].strip()
        
        # Step 2: Detect platform
        platform = None
        for p in CommandParser.PLATFORMS:
            if f"on {p}" in cmd_lower:
                platform = p
                cmd_lower = cmd_lower.replace(f"on {p}", "")
                break
        
        # Step 3: Detect browser
        browser = None
        for b in CommandParser.BROWSERS:
            patterns = [f"on {b}", f"in {b}", f"using {b}"]
            for pattern in patterns:
                if pattern in cmd_lower:
                    browser = b
                    cmd_lower = cmd_lower.replace(pattern, "")
                    break
            if browser:
                break
        
        query = cmd_lower.strip()
        
        return {
            "query": query,
            "platform": platform,
            "browser": browser
        }

    @staticmethod
    def parse_whatsapp(command: str) -> dict:
        """Parse WhatsApp messaging commands.

        Handles patterns like:
          "reply to hdk on whatsapp that hi i am doing good"
          "send message to mom on whatsapp that reached home"
          "whatsapp hdk that hello"
          "message hdk on whatsapp hi there"

        Returns:
            {
                "target": str,    # contact name
                "message": str,   # message text
                "valid": bool     # False if parsing failed
            }
        """
        cmd = command.strip()
        cmd_lower = cmd.lower()

        target = ""
        message = ""

        # ── Pattern 1: "reply to <name> on whatsapp that <msg>"
        #               "send message to <name> on whatsapp that <msg>"
        m = re.search(
            r'(?:reply to|send(?:\s+\w+)?\s+to|message)\s+(.+?)\s+(?:on\s+)?whatsapp\s+that\s+(.+)',
            cmd_lower
        )
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            # Recover original casing for message
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        # ── Pattern 2: "whatsapp <name> that <msg>"
        m = re.search(r'whatsapp\s+(.+?)\s+that\s+(.+)', cmd_lower)
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        # ── Pattern 3: "reply to <name> that <msg>"  (whatsapp implied)
        m = re.search(r'reply to\s+(.+?)\s+that\s+(.+)', cmd_lower)
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        # ── Pattern 4: "send <msg> on whatsapp" (targetless — recipient comes
        #    from the last sender/chat). Also "send <msg> to whatsapp".
        #    Only matches when NO contact name is given between the verb and
        #    "whatsapp", so "send message to mom on whatsapp that ..." stays
        #    with Pattern 1.
        m = re.search(r'^send\s+(.+?)\s+(?:on|to|via)\s+whatsapp$', cmd_lower)
        if m:
            message = m.group(1).strip()
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": "", "message": message, "valid": bool(message)}

        # ── Pattern 5: "reply <name> <msg>"  (no "to", no "that" — e.g.
        #    "reply vansh hi"). Must contain a contact token and a message.
        m = re.search(r'^reply\s+([a-z0-9_]+)\s+(.+)$', cmd_lower)
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        # ── Pattern 6: "whatsapp <name> <msg>"  (no "that")
        m = re.search(r'^whatsapp\s+([a-z0-9_]+)\s+(.+)$', cmd_lower)
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        return {"target": "", "message": "", "valid": False}
