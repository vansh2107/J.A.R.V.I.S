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
from execution.system_actions import SystemActions

class MediaController:
    """Universal media control system using Windows Media Transport API.

    Pause/resume use winsdk GlobalSystemMediaTransportControlsSessionManager
    to read the real OS-level playback state — works for browsers, Spotify,
    VLC, and any modern Windows media app without window-focus tricks.

    Next/previous/skip still use the platform-specific keyboard path because
    the transport API does not expose reliable skip support across all apps.
    """

    # Platform-specific control mappings (used for next/previous/skip only)
    CONTROLS = {
        "youtube": {
            "next":     "shift+n",
            "previous": "shift+p",
            "forward":  "l",
            "backward": "j",
        },
        "spotify": {
            "next":     "nexttrack",
            "previous": "prevtrack",
        },
        "vlc": {
            "next":     "n",
            "previous": "p",
        },
        "general": {
            "next":     "nexttrack",
            "previous": "prevtrack",
        },
    }

    # Track last active media source (for next/previous fallback)
    _last_media_type = None
    _last_media_hwnd = None

    # ── winsdk helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _run_async(coro):
        """Run an async coroutine synchronously from a sync context."""
        import asyncio
        try:
            # Python 3.10+: always create a fresh event loop to avoid
            # 'no current event loop' or 'loop is closed' errors.
            return asyncio.run(coro)
        except RuntimeError:
            # Already inside a running loop (e.g. winsdk asyncio thread)
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(asyncio.run, coro)
                return future.result(timeout=3)

    @staticmethod
    async def _get_session():
        """Return the current GlobalSystemMediaTransportControls session, or None."""
        try:
            from winsdk.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as MediaManager,
            )
            sessions = await MediaManager.request_async()
            return sessions.get_current_session()
        except Exception as e:
            logging.debug(f"MediaController._get_session: {e}")
            return None

    @staticmethod
    async def _get_playback_status() -> str:
        """
        Return 'playing', 'paused', or 'nothing' using the OS transport API.

        Playback status values:
          0 = Closed  1 = Opened  2 = Changing
          3 = Stopped  4 = Playing  5 = Paused
        """
        session = await MediaController._get_session()
        if session is None:
            return "nothing"
        try:
            status = session.get_playback_info().playback_status
            if status == 4:
                return "playing"
            elif status == 5:
                return "paused"
            else:
                return "nothing"
        except Exception as e:
            logging.debug(f"MediaController._get_playback_status: {e}")
            return "nothing"

    @staticmethod
    async def _pause_async() -> Tuple[bool, str]:
        """Pause via OS transport API with pyautogui playpause fallback."""
        session = await MediaController._get_session()
        if session is None:
            # No winsdk session — send playpause key directly and trust it works
            pyautogui.press("playpause")
            return True, "paused"
        status = await MediaController._get_playback_status()
        if status == "paused":
            return False, "Media is already paused"
        # Send the universal play/pause media key
        pyautogui.press("playpause")
        return True, "paused"

    @staticmethod
    async def _resume_async() -> Tuple[bool, str]:
        """Resume via OS transport API with pyautogui playpause fallback."""
        session = await MediaController._get_session()
        if session is None:
            # No winsdk session — send playpause key directly and trust it works
            pyautogui.press("playpause")
            return True, "resumed"
        status = await MediaController._get_playback_status()
        if status == "playing":
            return False, "Media is already playing"
        # Send the universal play/pause media key
        pyautogui.press("playpause")
        return True, "resumed"

    # ── Window detection (kept for next/previous) ─────────────────────────────

    @classmethod
    def detect_active_media(cls) -> Tuple[bool, Optional[int], str]:
        """Detect currently active media source window."""
        found, hwnd, media_type = SystemActions.find_media_window()
        if found:
            cls._last_media_type = media_type
            cls._last_media_hwnd = hwnd
        return found, hwnd, media_type

    @classmethod
    def get_last_media(cls) -> Tuple[Optional[str], Optional[int]]:
        """Get last known media source."""
        return cls._last_media_type, cls._last_media_hwnd

    # ── Public entry point ────────────────────────────────────────────────────

    @classmethod
    def execute_control(cls, action: str, memory: "JarvisMemory" = None) -> Tuple[bool, str]:
        """
        Execute a media control action.

        pause / resume / play  → winsdk OS transport API (real playback state)
        next / previous / skip → platform-specific keyboard path (unchanged)
        """
        action = action.lower().strip()

        # Normalise aliases
        if action in ("skip", "forward"):
            action = "next"
        elif action in ("prev", "back", "backward"):
            action = "previous"
        elif action == "resume":
            action = "play"

        # ── pause ─────────────────────────────────────────────────────────────
        if action == "pause":
            try:
                success, msg = cls._run_async(cls._pause_async())
                if success and memory:
                    memory.is_playing = False
                    memory.save_memory()
                return success, msg
            except Exception as e:
                logging.debug(f"MediaController pause error: {e}")
                return False, f"Pause failed: {e}"

        # ── play / resume ─────────────────────────────────────────────────────
        if action == "play":
            try:
                success, msg = cls._run_async(cls._resume_async())
                if success and memory:
                    memory.is_playing = True
                    memory.save_memory()
                return success, msg
            except Exception as e:
                logging.debug(f"MediaController resume error: {e}")
                return False, f"Resume failed: {e}"

        # ── next / previous — keyboard path ───────────────────────────────────
        found, hwnd, media_type = cls.detect_active_media()
        if not found:
            media_type, hwnd = cls.get_last_media()
            found = bool(media_type)

        if not found or not media_type:
            return False, "No active media detected"

        controls = cls.CONTROLS.get(media_type, cls.CONTROLS["general"])
        key = controls.get(action)
        if not key:
            return False, f"Action '{action}' not supported for {media_type}"

        success = cls._send_control(hwnd, media_type, key, action)
        if success and memory:
            memory.is_playing = True
            memory.save_memory()
        return (True, f"{action.capitalize()} executed") if success else (False, f"Failed to execute {action}")

    @classmethod
    def _send_control(cls, hwnd: Optional[int], media_type: str, key: str, action: str) -> bool:
        """Send a keyboard control to the media window (next/previous only)."""
        try:
            if media_type in ("youtube", "netflix"):
                if not hwnd:
                    return False
                win32gui.ShowWindow(hwnd, 9)
                win32gui.SetForegroundWindow(hwnd)
                time.sleep(0.6)
                if "+" in key:
                    pyautogui.hotkey(*key.split("+"))
                else:
                    pyautogui.press(key)
                time.sleep(0.4)
                return True
            else:
                if key in ("nexttrack", "prevtrack"):
                    pyautogui.press(key)
                    time.sleep(0.4)
                    return True
                if hwnd:
                    win32gui.ShowWindow(hwnd, 9)
                    win32gui.SetForegroundWindow(hwnd)
                    time.sleep(0.6)
                    pyautogui.press(key)
                    time.sleep(0.4)
                    return True
                return False
        except Exception as e:
            logging.error(f"MediaController._send_control failed: {e}")
            return False
