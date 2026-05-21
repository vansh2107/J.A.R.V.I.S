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
import win32process
from typing import Optional, Dict, Any, List, Tuple
import itertools
from utilities.colors import Colors
from modules.action_context import action_ctx, ActionType, PendingAction
from execution.system_actions import SystemActions
from utilities.logger import JarvisLogger

class QueryAutomation:
    """Intent-type classification system that selects platforms based on what kind
    of answer the query needs — not just what topic it's about.
    
    4 intent types: real_time, factual, explanation, entertainment
    Domain detection: sports, finance, medical, coding, legal, music, social, movies, weather, politics
    Max 2 platforms per query. 0 platforms for high-confidence factual queries.
    """
    
    # Confidence threshold for automation (unchanged)
    CONFIDENCE_THRESHOLD = 85
    
    # Platform URLs — base set + new domain-specific platforms
    PLATFORMS = {
        # Generic
        "google":               "https://www.google.com/search?q={}",
        "google_news":          "https://news.google.com/search?q={}",
        "youtube":              "https://www.youtube.com/results?search_query={}",
        "instagram_search":     "https://www.instagram.com/explore/search/keyword/?q={}",
        "maps":                 "https://www.google.com/maps/search/{}",
        # Domain-specific
        "crex":                 "https://crex.live",
        "google_search_sports": "https://www.google.com/search?q={}&sports=1",
        "google_finance":       "https://www.google.com/search?q={}&tbm=fin",
        "webmd":                "https://www.webmd.com/search/search_results/default.aspx?query={}",
        "stackoverflow":        "https://stackoverflow.com/search?q={}",
        "spotify_search":       "https://open.spotify.com/search/{}",
    }
    
    # ── Intent → Domain → Platform list (max 2 entries per list) ──────────────
    INTENT_PLATFORM_MAP = {
        "real_time": {
            "default":  ["google_news", "google"],
            "sports":   ["google_search_sports", "crex"],
            "finance":  ["google_finance", "google"],
            "weather":  ["google"],             # Google shows live weather card
            "politics": ["google_news", "google"],
        },
        "factual": {
            "default":  [],                     # answered inline — no browser
            "medical":  ["webmd"],
            "coding":   ["stackoverflow"],
            "legal":    ["google"],
        },
        "explanation": {
            "default":  ["google", "youtube"],
            "science":  ["google", "youtube"],
            "coding":   ["stackoverflow", "youtube"],
        },
        "entertainment": {
            "default":  ["youtube"],
            "social":   ["instagram_search", "youtube"],
            "music":    ["youtube", "spotify_search"],
            "movies":   ["youtube"],
        },
    }
    
    # ── Domain keyword lists (≤10 entries each) ────────────────────────────────
    DOMAIN_KEYWORDS = {
        "sports":   ["score", "match", "ipl", "cricket", "football", "nba", "goal", "winner", "league", "player"],
        "finance":  ["stock", "share", "market", "nifty", "sensex", "crypto", "bitcoin", "invest", "stock price", "finance"],
        "medical":  ["symptom", "disease", "medicine", "doctor", "treatment", "health", "pain", "cure", "fever", "virus"],
        "coding":   ["code", "error", "bug", "python", "javascript", "rest api", "syntax", "debug", "programming", "recursion"],
        "legal":    ["lawsuit", "legal advice", "court case", "legal rights", "section ipc", "judgment", "penalty", "lawyer", "attorney", "legislation"],
        "music":    ["song", "album", "artist", "lyrics", "playlist", "music", "track", "singer", "band", "concert"],
        "social":   ["reel", "meme", "trend", "viral", "instagram", "hashtag", "tiktok", "shorts", "influencer", "social media"],
        "movies":   ["movie", "film", "trailer", "review", "cast", "release date", "cinema", "series", "episode", "watch film"],
        "weather":  ["weather", "temperature", "rain", "forecast", "humidity", "climate", "wind", "storm", "snow", "sunny"],
        "politics": ["election", "vote", "political party", "minister", "government", "parliament", "bill", "policy", "president", "prime minister"],
    }

    @staticmethod
    def _detect_domain(query_text: str) -> str:
        """Detect the domain of a query from its keywords.
        Returns one of: sports, finance, medical, coding, legal, music,
                        social, movies, weather, politics, general
        """
        text_lower = query_text.lower()
        for domain, keywords in QueryAutomation.DOMAIN_KEYWORDS.items():
            if any(kw in text_lower for kw in keywords):
                return domain
        return "general"

    @staticmethod
    def should_automate(ai_data: Dict) -> bool:
        """Entry gate — unchanged confidence threshold logic."""
        if not ai_data:
            return False
        if ai_data.get("type", "").lower() != "query":
            return False
        if ai_data.get("intent", "") != "information_query":
            return False
        if ai_data.get("confidence", 0) < QueryAutomation.CONFIDENCE_THRESHOLD:
            logging.debug(f"QueryAutomation: Confidence too low ({ai_data.get('confidence')}% < {QueryAutomation.CONFIDENCE_THRESHOLD}%)")
            return False
        return True

    @staticmethod
    def execute_automation(ai_data: Dict, memory=None):
        """Execute platform automation using 4-tier intent classification.
        
        Flow:
          1. Read intent_type from AI output (fallback: infer from query_category)
          2. Detect domain from query_text keywords
          3. Look up INTENT_PLATFORM_MAP[intent_type][domain]
          4. If open_platforms == False → skip browser, AI answer only
          5. Open ≤2 platforms with contextual JARVIS feedback
        """

        entities    = ai_data.get("entities", {})
        query_text  = entities.get("query_text", "")
        query_category = entities.get("query_category", "general")
        location    = entities.get("location", "")

        if not query_text:
            return

        from jarvis import shared_hud, resolve_browser, _encode_query

        shared_hud.activate(query=query_text, platforms=[])
        shared_hud.update_status("SCANNING", "#ffaa00")
        shared_hud.set_progress(10)

        # ── 1. Resolve intent_type ─────────────────────────────────────────────
        intent_type = ai_data.get("intent_type", "").lower()
        if intent_type not in QueryAutomation.INTENT_PLATFORM_MAP:
            # Fallback: infer from query_category (backward compat)
            _fallback_map = {
                "news":    "real_time",
                "social":  "entertainment",
                "local":   "real_time",
                "general": "explanation",
            }
            intent_type = _fallback_map.get(query_category, "explanation")

        # ── 2. Check open_platforms flag ───────────────────────────────────────
        open_platforms = ai_data.get("open_platforms", True)  # default True for backward compat

        # ── 3. Detect domain ───────────────────────────────────────────────────
        domain = QueryAutomation._detect_domain(query_text)

        # ── FORCE real-time domains to always open platforms ───────────────────
        # AI sometimes sets open_platforms=False for real-time queries when it
        # thinks it can answer inline. For live data (scores, weather, news,
        # prices) we must always open a trusted source — never rely on AI alone.
        FORCE_OPEN_DOMAINS = {"sports", "weather", "finance", "politics", "general"}
        if intent_type == "real_time":
            open_platforms = True   # always open for any real_time query
        elif intent_type == "real_time" and domain in FORCE_OPEN_DOMAINS:
            open_platforms = True

        # ── 4. Resolve platform list ───────────────────────────────────────────
        intent_map  = QueryAutomation.INTENT_PLATFORM_MAP.get(intent_type, {})
        platform_keys = intent_map.get(domain, intent_map.get("default", []))
        platform_keys = platform_keys[:2]  # hard cap at 2

        # ── 5. Special case: local/maps queries ───────────────────────────────
        if query_category == "local":
            platform_keys = ["maps"]
            fuel_keywords = ["petrol", "diesel", "fuel", "gas", "pump"]
            if any(kw in query_text.lower() for kw in fuel_keywords):
                platform_keys = ["maps", "google"]
            open_platforms = True

        # ── 6. Browser selection ───────────────────────────────────────────────
        # YouTube platforms always open in Brave; everything else uses Chrome
        # unless the user explicitly names a browser in the query.
        user_browser = next(
            (b for b in ("brave", "edge", "firefox") if b in query_text.lower()), ""
        )
        if user_browser:
            browser = user_browser
        elif any(k in platform_keys for k in ("youtube", "spotify_search")):
            browser = "brave"
        else:
            browser = resolve_browser("information_query", {"browser": ""})

        # ── 7. Encode query ────────────────────────────────────────────────────
        search_text = query_text
        if location:
            # For local queries, append location if not already in text
            if isinstance(location, list):
                missing_locations = [str(loc) for loc in location if str(loc).lower() not in query_text.lower()]
                if missing_locations:
                    search_text = f"{query_text} {' '.join(missing_locations)}"
            else:
                loc_str = str(location)
                if loc_str.lower() not in query_text.lower():
                    search_text = f"{query_text} {loc_str}"
        encoded = _encode_query(search_text)

        # ── 8. Open platforms (if allowed) ────────────────────────────────────
        platforms_opened = []
        PLATFORM_LABELS = {
            "google":               "Google Search",
            "google_news":          "Google News",
            "youtube":              "YouTube",
            "instagram_search":     "Instagram",
            "maps":                 "Google Maps",
            "crex":                 "CREX",
            "google_search_sports": "Google Sports",
            "google_finance":       "Google Finance",
            "webmd":                "WebMD",
            "stackoverflow":        "Stack Overflow",
            "spotify_search":       "Spotify",
        }
        
        if open_platforms and platform_keys:
            shared_hud.update_platforms([PLATFORM_LABELS.get(k, k) for k in platform_keys])
            shared_hud.set_progress(50)
            shared_hud.update_status("OPENING PLATFORMS", "#ffaa00")

            for i, key in enumerate(platform_keys):
                url_template = QueryAutomation.PLATFORMS.get(key)
                if not url_template:
                    continue
                # Static URLs (no {} placeholder) are used as-is
                url = url_template.format(encoded) if "{}" in url_template else url_template
                SystemActions.open_url(url, browser_name=browser)
                platforms_opened.append(key)
                if i < len(platform_keys) - 1:
                    time.sleep(0.5)  # brief delay between tabs

        # ── 9. Contextual JARVIS feedback ─────────────────────────────────────
        if platforms_opened:
            labels = " and ".join(PLATFORM_LABELS.get(k, k) for k in platforms_opened)
            import jarvis
            jarvis.jarvis_say(f"Opening {labels} for that, Boss.", Colors.GREEN)
        # (no feedback when open_platforms=False — AI answer already shown above)

        # ── 10. Log ────────────────────────────────────────────────────────────
        JarvisLogger.log_action({
            "intent":           "query_automation",
            "query":            query_text,
            "category":         query_category,
            "intent_type":      intent_type,
            "domain":           domain,
            "platforms_opened": platforms_opened,
            "open_platforms":   open_platforms,
            "confidence":       ai_data.get("confidence", 0),
            "browser":          browser,
            "success":          True,
        })

        shared_hud.set_progress(100)
        shared_hud.update_status("COMPLETE", "#00ff99")
