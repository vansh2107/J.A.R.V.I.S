"""
RSSextractor.py — YouTube Channel ID Extractor for JARVIS
==========================================================

A standalone utility that extracts the UC... channel ID from any YouTube URL.
Run this script whenever you want to add new channels to JARVIS.

USAGE
-----
1. Edit the `channels` list at the bottom of this file with your YouTube URLs.
2. Run:
       python RSSextractor.py
3. Copy the printed UC... IDs into memory.json → youtube_channels.

SUPPORTED URL FORMATS
---------------------
  https://www.youtube.com/@TechnoGamerzOfficial      ← handle URL  (most common)
  https://www.youtube.com/channel/UCo8bcnLyZH8tBIH9V1mLgqQ  ← direct channel URL
  https://www.youtube.com/watch?v=dQw4w9WgXcQ        ← video URL
  https://www.youtube.com/c/ChannelName               ← legacy /c/ URL
  https://youtu.be/dQw4w9WgXcQ                        ← short video URL

HOW IT WORKS
------------
Step 1 — Direct channel URL (/channel/UC...)
    If the URL already contains /channel/UC, extract the ID directly.
    Validate it by checking the RSS feed returns at least one entry.

Step 2 — Video URL (watch?v= or youtu.be/)
    Call YouTube's free oEmbed API to get the channel's author_url,
    then extract the channel ID from that URL.

Step 3 — Handle / custom URL (@username or /c/Name)
    Fetch the channel page HTML.
    Search for the pattern  "externalId":"UC..."  in the page source.
    Validate the extracted ID via RSS.

Validation — validate_channel(channel_id)
    Parses https://www.youtube.com/feeds/videos.xml?channel_id=CHANNEL_ID
    using feedparser. Returns True if the feed has at least one entry.

REQUIREMENTS
------------
    pip install requests feedparser
    (Both are already in requirements.txt)

NO API KEY REQUIRED — uses only public endpoints.
"""

import re
import sys
import time
import requests
import feedparser

# ── ANSI Colors ───────────────────────────────────────────────────────────────
class Colors:
    CYAN    = '\033[38;5;45m'
    GREEN   = '\033[38;5;82m'
    RED     = '\033[38;5;196m'
    YELLOW  = '\033[38;5;220m'
    BOLD    = '\033[1m'
    DIM     = '\033[2m'
    END     = '\033[0m'

# ── Constants ─────────────────────────────────────────────────────────────────

RSS_TEMPLATE  = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
OEMBED_URL    = "https://www.youtube.com/oembed"
HEADERS       = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
REQUEST_DELAY = 1.5   # seconds between requests — be polite to YouTube


# ── Step helpers ──────────────────────────────────────────────────────────────

def validate_channel(channel_id: str) -> bool:
    """Return True if the RSS feed for channel_id has at least one entry."""
    try:
        url  = RSS_TEMPLATE.format(channel_id=channel_id)
        feed = feedparser.parse(url)
        return bool(feed.entries)
    except Exception:
        return False


def extract_from_channel_url(url: str):
    """
    STEP 1 — Direct /channel/UC... URL.

    Example:
        https://www.youtube.com/channel/UCo8bcnLyZH8tBIH9V1mLgqQ
                                        ^^^^^^^^^^^^^^^^^^^^^^^^^^^
    Extract the UC... segment directly from the path.
    """
    match = re.search(r"/channel/(UC[\w-]{20,})", url)
    if match:
        channel_id = match.group(1)
        if validate_channel(channel_id):
            return channel_id
    return None


def extract_from_video_url(url: str):
    """
    STEP 2 — Video URL (watch?v= or youtu.be/).

    Uses YouTube's free oEmbed endpoint to get the channel's author_url,
    then extracts the channel ID from that URL.

    Example oEmbed response:
        {
          "author_url": "https://www.youtube.com/channel/UCo8bcnLyZH8tBIH9V1mLgqQ",
          ...
        }
    """
    # Normalise youtu.be short links
    if "youtu.be/" in url:
        video_id = url.split("youtu.be/")[-1].split("?")[0]
        url = f"https://www.youtube.com/watch?v={video_id}"

    if "watch?v=" not in url:
        return None

    try:
        res = requests.get(
            OEMBED_URL,
            params={"url": url, "format": "json"},
            headers=HEADERS,
            timeout=10
        )
        if res.status_code != 200:
            return None

        author_url = res.json().get("author_url", "")
        return extract_from_channel_url(author_url)

    except Exception:
        return None


def extract_from_handle_url(url: str):
    """
    STEP 3 — Handle / custom URL  (@username  or  /c/Name).

    Fetches the channel page HTML and searches for the hidden field:
        "externalId":"UCxxxxxxxxxxxxxxxxxxxxxxxxx"

    This field is always present in YouTube channel pages and contains
    the canonical UC... channel ID regardless of the URL format used.
    """
    try:
        res = requests.get(url, headers=HEADERS, timeout=12)
        if res.status_code != 200:
            print(f"  {Colors.RED}[!]{Colors.END} HTTP {res.status_code} fetching page: {Colors.DIM}{url}{Colors.END}")
            return None

        html = res.text

        # Primary pattern — externalId field in page JSON
        match = re.search(r'"externalId"\s*:\s*"(UC[\w-]{20,})"', html)
        if match:
            channel_id = match.group(1)
            if validate_channel(channel_id):
                return channel_id

        # Fallback — channelId field
        match = re.search(r'"channelId"\s*:\s*"(UC[\w-]{20,})"', html)
        if match:
            channel_id = match.group(1)
            if validate_channel(channel_id):
                return channel_id

        print(f"  {Colors.YELLOW}[!]{Colors.END} Could not find channel ID in page source: {Colors.DIM}{url}{Colors.END}")
        return None

    except Exception as e:
        print(f"  {Colors.RED}[!]{Colors.END} Error fetching page {Colors.DIM}{url}{Colors.END}: {e}")
        return None


# ── Main extractor ────────────────────────────────────────────────────────────

def get_channel_id(url: str):
    """
    Master extractor — tries all three strategies in order.

    Returns the UC... channel ID string, or None if extraction fails.

    Strategy order:
        1. Direct /channel/UC... URL  → extract from path
        2. Video URL                  → oEmbed API → author_url
        3. Handle / custom URL        → fetch HTML → externalId field
    """
    url = url.strip()

    # ── Strategy 1: direct channel URL ───────────────────────────────────────
    if "/channel/UC" in url:
        result = extract_from_channel_url(url)
        if result:
            return result

    # ── Strategy 2: video URL ─────────────────────────────────────────────────
    if "watch?v=" in url or "youtu.be/" in url:
        result = extract_from_video_url(url)
        if result:
            return result

    # ── Strategy 3: handle / custom URL ──────────────────────────────────────
    return extract_from_handle_url(url)


# ── CLI runner ────────────────────────────────────────────────────────────────

def run(channels: list):
    """
    Process a list of YouTube URLs and print the extracted channel IDs.

    Output format (copy-paste ready for memory.json):
        Link   : https://www.youtube.com/@TechnoGamerzOfficial
        Channel: TechnoGamerzOfficial
        ID     : UCo8bcnLyZH8tBIH9V1mLgqQ
        RSS    : https://www.youtube.com/feeds/videos.xml?channel_id=UCo8bcnLyZH8tBIH9V1mLgqQ
    """
    print()
    print(f"{Colors.CYAN}{Colors.BOLD}" + "=" * 60 + Colors.END)
    print(f"{Colors.CYAN}{Colors.BOLD}  JARVIS — YouTube Channel ID Extractor{Colors.END}")
    print(f"{Colors.CYAN}{Colors.BOLD}" + "=" * 60 + Colors.END)
    print()

    results   = []
    failed    = []

    for i, url in enumerate(channels):
        print(f"{Colors.DIM}[{i+1}/{len(channels)}]{Colors.END} Processing: {Colors.YELLOW}{url}{Colors.END}")

        channel_id = get_channel_id(url)

        if channel_id:
            # Get channel name from RSS feed
            try:
                feed = feedparser.parse(RSS_TEMPLATE.format(channel_id=channel_id))
                channel_name = feed.feed.get("title", "Unknown")
            except Exception:
                channel_name = "Unknown"

            rss_url = RSS_TEMPLATE.format(channel_id=channel_id)
            print(f"  {Colors.GREEN}✔{Colors.END}  Channel : {Colors.BOLD}{channel_name}{Colors.END}")
            print(f"     ID      : {Colors.CYAN}{channel_id}{Colors.END}")
            print(f"     RSS     : {Colors.DIM}{rss_url}{Colors.END}")
            results.append({"url": url, "name": channel_name, "id": channel_id})
        else:
            print(f"  {Colors.RED}✘{Colors.END}  Failed to extract channel ID.")
            failed.append(url)

        print()

        # Polite delay between requests
        if i < len(channels) - 1:
            time.sleep(REQUEST_DELAY)

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"{Colors.CYAN}" + "=" * 60 + Colors.END)
    print(f"  Done — {Colors.GREEN}{len(results)} succeeded{Colors.END}, {Colors.RED}{len(failed)} failed{Colors.END}")
    print(f"{Colors.CYAN}" + "=" * 60 + Colors.END)
    print()

    if results:
        print(f"Copy these IDs into {Colors.YELLOW}memory.json → youtube_channels{Colors.END}:\n")
        print(f'  {Colors.DIM}"youtube_channels": [{Colors.END}')
        for r in results:
            print(f'    {Colors.GREEN}"{r["id"]}"{Colors.END},{Colors.DIM}   // {r["name"]}{Colors.END}')
        print(f'  {Colors.DIM}]{Colors.END}')
        print()

    if failed:
        print(f"{Colors.RED}Failed URLs (check manually):{Colors.END}")
        for f in failed:
            print(f"  {Colors.DIM}- {f}{Colors.END}")
        print()


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # ──────────────────────────────────────────────────────────────────────────
    # EDIT THIS LIST with your YouTube channel URLs, then run:
    #     python RSSextractor.py
    # ──────────────────────────────────────────────────────────────────────────
    channels = [
        "https://www.youtube.com/@TechnoGamerzOfficial",
        "https://www.youtube.com/@TechBurner",
        # Add more URLs here — any format works:
        # "https://www.youtube.com/channel/UCo8bcnLyZH8tBIH9V1mLgqQ",
        # "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        # "https://youtu.be/dQw4w9WgXcQ",
        # "https://www.youtube.com/c/ChannelName",
    ]

    run(channels)
