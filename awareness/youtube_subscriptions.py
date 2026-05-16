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

class YouTubeSubscriptions:
    """Monitors subscribed YouTube channels for new uploads via RSS (feedparser).

    No API key or quota required — uses the public YouTube Atom feed:
        https://www.youtube.com/feeds/videos.xml?channel_id=CHANNEL_ID

    memory.json keys used:
        youtube_channels      → list of channel IDs to monitor
        youtube_seen_videos   → list of video IDs already announced
        last_youtube_check    → ISO timestamp of the last successful check

    Design rules:
    - Never crashes JARVIS on network failure or bad feed.
    - Announces at most MAX_SHOW new videos per cycle.
    - Stores pending videos so "play it" opens the correct URL.
    - Caps youtube_seen_videos at MAX_SEEN_STORE to prevent unbounded growth.
    - Adds a short delay between channel fetches to avoid hammering the network.
    """

    MAX_SHOW        = 3     # max videos announced per cycle
    MAX_SEEN_STORE  = 500   # max video IDs kept in memory
    MAX_PER_CHANNEL = 3     # entries to read from each feed
    FETCH_DELAY     = 1.0   # seconds between channel fetches

    RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

    # Holds the last announced video list so "play it" works
    _pending_videos: list = []

    # ── Core RSS fetch (single channel) ──────────────────────────────────────

    @classmethod
    def get_latest_videos(cls, channel_id: str) -> list:
        """Fetch the latest uploads for one channel via feedparser RSS.

        Returns up to MAX_PER_CHANNEL entries:
            [{"id": str, "title": str, "link": str, "channel": str}]
        Returns [] silently on any network or parse error.
        """
        import feedparser

        url = cls.RSS_URL.format(channel_id=channel_id)
        try:
            feed = feedparser.parse(url)

            # feedparser sets bozo=True on malformed XML but still parses what it can
            if feed.get("bozo") and not feed.entries:
                logging.debug(
                    f"YouTube fetch failed for channel {channel_id}: "
                    f"malformed feed ({feed.get('bozo_exception', 'unknown error')})"
                )
                return []

            if not feed.entries:
                logging.debug(f"YouTube fetch: empty feed for channel {channel_id}.")
                return []

            channel_name = feed.feed.get("title", "Unknown")
            videos = []

            for entry in feed.entries[: cls.MAX_PER_CHANNEL]:
                # video ID: yt_videoid attribute (feedparser maps yt:videoId)
                video_id = getattr(entry, "yt_videoid", "") or ""

                # Fallback: extract from entry.id  →  "yt:video:VIDEO_ID"
                if not video_id:
                    raw = entry.get("id", "")
                    video_id = raw.split(":")[-1] if ":" in raw else ""

                title = entry.get("title", "Untitled")
                link  = entry.get("link", f"https://www.youtube.com/watch?v={video_id}")

                if video_id:
                    videos.append({
                        "id":      video_id,
                        "title":   title,
                        "link":    link,
                        "channel": channel_name,
                    })

            return videos

        except Exception as e:
            logging.debug(f"YouTube fetch failed for channel {channel_id}: {e}")
            return []

    # ── New-video detector ────────────────────────────────────────────────────

    @classmethod
    def check_new_uploads(cls, memory) -> list:
        """Loop through youtube_channels, fetch RSS, return only unseen videos.

        Adds new video IDs to memory.youtube_seen_videos immediately so
        subsequent calls in the same session never re-announce.
        Returns a flat list of new video dicts (may be empty).
        """
        channel_ids = memory.youtube_channels
        if not channel_ids:
            return []

        seen      = set(memory.youtube_seen_videos)
        new_videos = []

        for channel_id in channel_ids:
            try:
                videos = cls.get_latest_videos(channel_id)
                for v in videos:
                    if v["id"] not in seen:
                        new_videos.append(v)
                        seen.add(v["id"])                        # dedup within this run
                        memory.youtube_seen_videos.append(v["id"])  # persist later
            except Exception as e:
                logging.debug(f"YouTubeSubscriptions.check_new_uploads error ({channel_id}): {e}")

            time.sleep(cls.FETCH_DELAY)   # polite delay between channels

        return new_videos

    # ── Announcer ─────────────────────────────────────────────────────────────

    @classmethod
    def notify_new_videos(cls, new_videos: list, startup: bool = False):
        """Speak and print new video notifications.

        Args:
            new_videos: list returned by check_new_uploads()
            startup:    True  → "Boss, you have new video …" (offline catch-up)
                        False → "New video detected: …"      (real-time)
        """
        if not new_videos:
            return

        show = new_videos[: cls.MAX_SHOW]
        cls._pending_videos = show   # store for "play it"

        for v in show:
            if startup:
                import jarvis
                jarvis.jarvis_say(
                    f"Boss, you have new video '{v['title']}' from {v['channel']}.",
                    Colors.GREEN
                )
            else:
                import jarvis
                jarvis.jarvis_say(
                    f"New video detected: '{v['title']}' from {v['channel']}.",
                    Colors.GREEN
                )

        # Inject into central Action Context for "play it" support
        first_video = show[0]
        url = first_video.get("link") or f"https://www.youtube.com/watch?v={first_video['id']}"
        action_ctx.update_ctx(active_media=first_video['title'], active_media_url=url)
        action_ctx.set_pending(PendingAction(
            type=ActionType.BROWSER_TARGET,
            target=url,
            payload={"url": url},
            source="youtube_subscriptions",
            description=f"Play YouTube video: {first_video['title']}"
        ))

        import jarvis
        jarvis.jarvis_say("Say 'play it' to watch the first one, Boss.", Colors.MAGENTA)

    # ── Memory persistence ────────────────────────────────────────────────────

    @staticmethod
    def update_memory(memory):
        """Persist youtube_seen_videos and last_youtube_check to memory.json.

        Caps youtube_seen_videos at MAX_SEEN_STORE to prevent unbounded growth.
        """
        # Trim oldest entries if over the cap
        if len(memory.youtube_seen_videos) > YouTubeSubscriptions.MAX_SEEN_STORE:
            memory.youtube_seen_videos = (
                memory.youtube_seen_videos[-YouTubeSubscriptions.MAX_SEEN_STORE:]
            )
        memory.last_youtube_check = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        memory.save_memory()

    # ── "play it" handler ─────────────────────────────────────────────────────

    @classmethod
    def handle_play_it(cls, cmd_lower: str) -> bool:
        """Intercept 'play it' / 'play first' / 'play the first one' etc.

        Opens the first pending video on YouTube in the default browser.
        Returns True if the command was consumed, False otherwise.
        """
        PLAY_PHRASES = {
            "play it", "play the video", "play first",
            "play the first one", "yes play it", "open it",
        }
        if cmd_lower not in PLAY_PHRASES:
            return False

        if not cls._pending_videos:
            import jarvis
            jarvis.jarvis_say("No video queued right now, Boss.", Colors.YELLOW)
            return True

        video = cls._pending_videos[0]
        url   = video.get("link") or f"https://www.youtube.com/watch?v={video['id']}"
        import jarvis
        jarvis.jarvis_say(f"Opening '{video['title']}' by {video['channel']}, Boss.", Colors.CYAN)
        SystemActions.open_url(url, browser_name="brave")
        cls._pending_videos = []   # clear after playing
        return True

    # ── Background periodic watcher ───────────────────────────────────────────

    @classmethod
    def youtube_watcher(cls, memory, interval: int = 1800):
        """Background loop — checks RSS feeds every `interval` seconds (default 30 min).

        Designed to run in a daemon thread. Silently handles all errors.
        """
        logging.debug(
            f"YouTubeSubscriptions: RSS watcher started (interval={interval}s)."
        )
        while True:
            try:
                time.sleep(interval)
                logging.debug("YouTubeSubscriptions: watcher polling RSS feeds...")
                new_videos = cls.check_new_uploads(memory)
                cls.notify_new_videos(new_videos, startup=False)
                cls.update_memory(memory)
            except Exception as e:
                logging.debug(f"YouTubeSubscriptions.youtube_watcher error: {e}")

    # ── Legacy / compat wrappers ──────────────────────────────────────────────

    @classmethod
    def show_updates(cls, memory) -> bool:
        """Backward-compatible wrapper used by daily_briefing and other callers."""
        new_videos = cls.check_new_uploads(memory)
        cls.notify_new_videos(new_videos, startup=True)
        cls.update_memory(memory)
        return bool(new_videos)
