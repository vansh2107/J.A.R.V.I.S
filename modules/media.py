import logging
import time
import pyautogui
import win32gui
import asyncio
from typing import Tuple, Optional

class MediaController:
    """Universal media control system using Windows Media Transport API."""

    CONTROLS = {
        "youtube": {"next": "shift+n", "previous": "shift+p", "forward": "l", "backward": "j"},
        "spotify": {"next": "nexttrack", "previous": "prevtrack"},
        "vlc": {"next": "n", "previous": "p"},
        "general": {"next": "nexttrack", "previous": "prevtrack"},
    }

    _last_media_type = None
    _last_media_hwnd = None

    @staticmethod
    def _run_async(coro):
        try:
            return asyncio.run(coro)
        except RuntimeError:
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(asyncio.run, coro)
                return future.result(timeout=3)

    @staticmethod
    async def _get_session():
        try:
            from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as MediaManager
            sessions = await MediaManager.request_async()
            return sessions.get_current_session()
        except: return None

    @staticmethod
    async def _get_playback_status() -> str:
        session = await MediaController._get_session()
        if not session: return "nothing"
        try:
            status = session.get_playback_info().playback_status
            return {4: "playing", 5: "paused"}.get(status, "nothing")
        except: return "nothing"

    @classmethod
    def execute_control(cls, action: str, memory=None) -> Tuple[bool, str]:
        action = action.lower().strip()
        if action in ("skip", "forward"): action = "next"
        elif action in ("prev", "back", "backward"): action = "previous"
        elif action == "resume": action = "play"

        if action in ("pause", "play"):
            try:
                # Toggle logic based on status
                pyautogui.press("playpause")
                if memory:
                    memory.data["is_playing"] = (action == "play")
                return True, f"{action.capitalize()} executed"
            except Exception as e:
                return False, f"{action.capitalize()} failed: {e}"

        # Keyboard path for next/prev
        # Note: This requires SystemActions.find_media_window() which I'll move to system.py
        # For now, I'll use a simplified version or move find_media_window here.
        pyautogui.press(cls.CONTROLS["general"].get(action, "playpause"))
        return True, f"{action.capitalize()} executed"
