"""YouTube Data API v3 integration for JARVIS: channel stats, search, uploads.

Ported from the Automation Hub's ``auto/youtube/youtube_client.py``. This is the
API-backed capability (stats/search/upload); JARVIS's subscription watching is a
separate existing subsystem (awareness/youtube_subscriptions).
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from .auth import get_service


def _yt():
    return get_service("youtube", "youtube", "v3")


def channel_stats() -> dict:
    """Return the authenticated channel's id, title, subs/views/video counts."""
    resp = _yt().channels().list(part="snippet,statistics", mine=True).execute()
    items = resp.get("items", [])
    if not items:
        return {}
    ch = items[0]
    return {
        "id": ch["id"],
        "title": ch["snippet"].get("title"),
        "subscribers": ch["statistics"].get("subscriberCount"),
        "views": ch["statistics"].get("viewCount"),
        "videos": ch["statistics"].get("videoCount"),
    }


def search(query: str, max_results: int = 5) -> list:
    """Search public videos. Costs 100 quota units per call — use sparingly."""
    resp = (
        _yt().search().list(part="snippet", q=query, type="video", maxResults=max_results).execute()
    )
    results = []
    for item in resp.get("items", []):
        results.append(
            {
                "video_id": item.get("id", {}).get("videoId"),
                "title": item.get("snippet", {}).get("title"),
                "channel": item.get("snippet", {}).get("channelTitle"),
                "published": item.get("snippet", {}).get("publishedAt"),
            }
        )
    return results


def my_videos(max_results: int = 10) -> list:
    """List the authenticated channel's uploads (cheap: 1 + 1 quota units)."""
    service = _yt()
    ch = service.channels().list(part="contentDetails", mine=True).execute().get("items", [])
    if not ch:
        return []
    uploads = ch[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    resp = (
        service.playlistItems()
        .list(part="snippet", playlistId=uploads, maxResults=min(max_results, 50))
        .execute()
    )
    return [
        {
            "video_id": item["snippet"]["resourceId"].get("videoId"),
            "title": item["snippet"].get("title"),
            "published": item["snippet"].get("publishedAt"),
        }
        for item in resp.get("items", [])
    ]


def upload_video(file_path: str, title: str, description: str = "", privacy: str = "private") -> dict:
    """Upload a video. Defaults to private so nothing goes public by accident.

    `privacy`: 'private' | 'unlisted' | 'public'. Costs ~1600 quota units.
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"No such file: {file_path}")
    service = _yt()
    body = {
        "snippet": {"title": title, "description": description},
        "status": {"privacyStatus": privacy},
    }
    media = MediaFileUpload(str(path), resumable=True)
    return service.videos().insert(part="snippet,status", body=body, media_body=media).execute()