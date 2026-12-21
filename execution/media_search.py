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
import win32process
from execution.system_actions import SystemActions

class MediaSearcher:
    """Handles searching and playing media with Auto-Play capability."""
    
    @staticmethod
    def play_song(query: str, platform: str = "youtube", browser_exec: str = None, output: Optional[Any] = None):
        """# UPDATED: Searches and plays a song with True Tab Reuse (No new tabs)."""
        from config import Config
        from core.output import NullOutputSink

        sink = output if output is not None else NullOutputSink()
        # # NEW: Detect 'new tab' request
        query_lower = query.lower()
        force_new = any(kw in query_lower for kw in ["new tab", "another tab", "fresh tab", "new window"])
        
        # 1. Clean Query: Remove browser, platform and control keywords
        clean_query = query_lower
        browsers = Config.SUPPORTED_BROWSERS
        platforms = Config.SUPPORTED_PLATFORMS
        modifiers = ["on", "in", "using", "with"]
        new_tab_keywords = ["new tab", "another tab", "fresh tab", "new window"]
        
        for kw in new_tab_keywords:
            clean_query = clean_query.replace(kw, "")

        for b in browsers:
            for m in modifiers:
                clean_query = clean_query.replace(f"{m} {b}", "")
            clean_query = clean_query.replace(b, "")
            
        for p in platforms:
            for m in modifiers:
                clean_query = clean_query.replace(f"{m} {p}", "")
            clean_query = clean_query.replace(p, "")
            
        clean_query = clean_query.strip()
        query_encoded = clean_query.replace(" ", "+")

        # 2. Generate Target URL (Determine direct video or search)
        target_url = ""
        if "spotify" in platform.lower():
            target_url = f"https://open.spotify.com/search/{query_encoded}"
        else:
            # Use yt-dlp to get a direct video URL (autoplay)
            # Attempt 1: exact clean_query
            # Attempt 2: clean_query + "song" (helps with short/ambiguous titles)
            direct_url = None
            try:
                import yt_dlp
                ydl_opts = {
                    'quiet': True,
                    'no_warnings': True,
                    'extract_flat': True,
                    'socket_timeout': 10,
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    result = ydl.extract_info(f"ytsearch1:{clean_query}", download=False)
                    if result and result.get('entries'):
                        entry = result['entries'][0]
                        video_id = entry.get('id')
                        if video_id:
                            direct_url = f"https://www.youtube.com/watch?v={video_id}&autoplay=1"
                            logging.debug(f"yt-dlp found: {direct_url}")
            except Exception as e:
                logging.warning(f"yt-dlp search failed for '{clean_query}': {e}")

            target_url = direct_url if direct_url else f"https://www.youtube.com/results?search_query={query_encoded}"
        
        # 3. Smart Tab Reuse Logic
        found, hwnd, media_type = SystemActions.find_media_window()
        
        if found and not force_new:
            sink.say(f"Reusing existing {media_type.capitalize()} session, Boss.", Colors.CYAN)
            if SystemActions.focus_app(media_type):
                time.sleep(0.6) # Wait for window to stabilize
                
                # Special Case: Spotify Desktop App (doesn't have an address bar)
                is_spotify_app = False
                try:
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    if "spotify.exe" in psutil.Process(pid).name().lower():
                        is_spotify_app = True
                except: pass

                if is_spotify_app:
                    # Use Spotify URI protocol for instant app reuse
                    os.startfile(f"spotify:search:{query_encoded}")
                    return
                else:
                    # Browser-based Tab Reuse (Brave/Chrome/Edge)
                    pyautogui.hotkey('ctrl', 'l') # Focus Address Bar
                    time.sleep(0.2)
                    pyautogui.write(target_url) # Type URL directly
                    pyautogui.press('enter')
                    time.sleep(2.5)  # let navigation start before minimizing
                    MediaSearcher._minimize_media_window(hwnd)
                    return
        
        # 4. Fallback: Open in new tab
        if force_new:
            sink.say("Opening in new tab, Boss.", Colors.CYAN)

        browser_app = SystemActions.BROWSERS.get(browser_exec, browser_exec) if browser_exec else "default browser"
        logging.debug(f"Executing '{clean_query}' on {platform.upper()} using {browser_app}")
        SystemActions.open_url(target_url, browser_exec, force_new=force_new)
        # Wait for browser to open and page to start loading before minimizing
        time.sleep(4.0)
        MediaSearcher._minimize_media_window()

    @staticmethod
    def _minimize_media_window(hwnd=None):
        """Minimize the browser/media window so music plays in the background."""
        try:
            import win32con
            if hwnd:
                win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
                return
            # No hwnd supplied — find the foreground window and minimize it
            fg = win32gui.GetForegroundWindow()
            if fg:
                win32gui.ShowWindow(fg, win32con.SW_MINIMIZE)
        except Exception as e:
            logging.debug(f"Minimize media window failed: {e}")
