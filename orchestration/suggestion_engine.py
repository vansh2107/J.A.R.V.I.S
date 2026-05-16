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
from cognition.intent_router import IntentRouter
import random

class SuggestionEngine:
    """Analyzes user behavior from memory and generates 1 smart suggestion
    after every command execution.

    Suggestions are context-aware — only intents that make sense as a
    follow-up to the last command are considered. For information_query
    intents, domain-specific suggestions take priority over generic ones.
    Avoids repeating the last suggestion.
    """

    last_suggestion = None  # class-level state to prevent repetition

    # Maps last_intent → which intent categories are valid follow-ups.
    VALID_FOLLOWUPS: dict = {
        "open_app":         ["open", "play"],
        "play_song":        ["play"],
        "media_control":    ["play"],
        "system_action":    ["open", "play"],
        "translate":        ["translate"],
        "analyze_data":     ["analyze"],
        "information_query":["open", "search", "domain"],  # domain = query follow-ups
        "get_weather":      ["open", "domain"],
        "get_system_info":  [],
        "none":             [],
    }

    # Intent keywords used to classify a suggestion string
    _INTENT_KEYWORDS: dict = {
        "open":     ("open ", "go to ", "launch "),
        "play":     ("play ",),
        "analyze":  ("analyze ",),
        "translate":("translate ",),
        "search":   ("search ", "what ", "how ", "why "),
        "domain":   ("check ", "view ", "read ", "watch "),  # domain follow-ups
    }

    # Domain keyword → suggestion text
    # Ordered: more specific domains first
    _DOMAIN_RULES: list = [
        # Sports
        (["ipl", "match", "score", "cricket", "football", "nba", "goal",
          "winner", "league", "player", "wicket", "over", "innings"],
         "check live score"),
        # Weather
        (["weather", "temperature", "rain", "forecast", "humidity",
          "climate", "wind", "storm", "sunny"],
         "check weekly forecast"),
        # Finance
        (["stock", "market", "crypto", "bitcoin", "nifty", "sensex",
          "share", "invest", "price", "rate"],
         "view detailed chart"),
        # News / headlines
        (["news", "headline", "latest", "breaking", "update", "election",
          "vote", "government", "minister"],
         "read full article"),
        # Movies / entertainment
        (["movie", "film", "trailer", "series", "episode", "cast",
          "release", "watch"],
         "watch trailer"),
    ]

    @classmethod
    def _domain_suggestion(cls, query_text: str) -> str:
        """Return a domain-specific suggestion for an information query, or None."""
        q = query_text.lower()
        for keywords, suggestion in cls._DOMAIN_RULES:
            if any(kw in q for kw in keywords):
                return suggestion
        return None

    @classmethod
    def _suggestion_category(cls, text: str) -> str:
        """Return the intent category a suggestion string belongs to."""
        t = text.lower()
        for category, prefixes in cls._INTENT_KEYWORDS.items():
            if any(t.startswith(p) for p in prefixes):
                return category
        return "other"

    @classmethod
    def _is_allowed(cls, suggestion: str, allowed_categories: list) -> bool:
        """Return True if the suggestion belongs to one of the allowed categories."""
        if not allowed_categories:
            return False
        return cls._suggestion_category(suggestion) in allowed_categories

    @staticmethod
    def call_llm(prompt: str) -> str:
        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            return ""
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
            "max_tokens": 50
        }
        try:
            res = requests.post(endpoint, headers=headers, json=payload, timeout=5)
            if res.status_code == 200:
                return res.json()["choices"][0]["message"]["content"].strip()
        except Exception:
            pass
        return ""

    @staticmethod
    def generate(memory, last_intent: str, entities: dict):
        if not hasattr(memory, "recent_intents"):
            memory.recent_intents = []
        if not hasattr(memory, "patterns"):
            memory.patterns = {}
        if not hasattr(memory, "session_mode"):
            memory.session_mode = "general"

        # Update tracking
        memory.recent_intents.append(last_intent)
        if len(memory.recent_intents) > 10:
            memory.recent_intents.pop(0)
            
        if len(memory.recent_intents) >= 3:
            key = tuple(memory.recent_intents[-3:-1])
            val = memory.recent_intents[-1]
            if key not in memory.patterns:
                memory.patterns[key] = []
            if val not in memory.patterns[key]:
                memory.patterns[key].append(val)

        # STEP 1: ADD INPUT CONTEXT
        context = {
            "last_intent": last_intent,
            "entities": entities,
            "recent_intents": memory.recent_intents,
            "session_mode": memory.session_mode,
        }

        # STEP 2: BEHAVIOR MATCH (PRIORITY 1)
        behavior_result = None
        if len(memory.recent_intents) >= 2:
            pattern_key = tuple(memory.recent_intents[-2:])
            if pattern_key in memory.patterns and memory.patterns[pattern_key]:
                behavior_result = random.choice(memory.patterns[pattern_key])

        # STEP 3: DOMAIN RULES (PRIORITY 2)
        domain_result = None
        if context["session_mode"] == "work":
            domain_result = "export results"
        elif context["session_mode"] == "entertainment":
            domain_result = "play next song"

        # Check existing domain rule logic if nothing found yet
        if not domain_result and last_intent in ("information_query", "get_weather"):
            query_text = (entities.get("query_text", "") or entities.get("query", ""))
            if query_text:
                domain_sug = SuggestionEngine._domain_suggestion(query_text)
                if domain_sug:
                    domain_result = domain_sug

        # STEP 4: AI SUGGESTION (PRIORITY 3)
        ai_result = None
        if not behavior_result and not domain_result:
            prompt = f"""
User just did: {context['last_intent']}
Recent actions: {context['recent_intents']}
Domain: {context['session_mode']}

Suggest ONE useful next action.
Rules:
- Keep it short (max 5 words)
- No random suggestions
- Must be logical continuation
"""
            ai_output = SuggestionEngine.call_llm(prompt)
            if ai_output:
                # STEP 5: FILTER AI OUTPUT
                bad_keywords = ["play music", "open chrome"]
                if not any(k in ai_output.lower() for k in bad_keywords):
                    ai_result = ai_output.strip().lower()

        # STEP 6: FINAL DECISION
        suggestion = (
            behavior_result or
            domain_result or
            ai_result
        )

        # STEP 7: ANTI-SPAM
        if suggestion == SuggestionEngine.last_suggestion:
            return None

        SuggestionEngine.last_suggestion = suggestion
        return suggestion
