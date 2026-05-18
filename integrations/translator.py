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

class TranslationEngine:
    """Translates text between any languages using Google Translate (no API key needed).
    
    Auto-detects source language. Defaults target to English if not specified.
    Uses the free gtx endpoint — no quota, no key, works offline-tolerant.
    """

    # Map common language names to BCP-47 codes accepted by the gtx endpoint
    LANG_CODES = {
        "english": "en", "hindi": "hi", "french": "fr", "spanish": "es",
        "german": "de", "italian": "it", "portuguese": "pt", "russian": "ru",
        "japanese": "ja", "chinese": "zh-CN", "arabic": "ar", "korean": "ko",
        "dutch": "nl", "turkish": "tr", "polish": "pl", "swedish": "sv",
        "danish": "da", "norwegian": "no", "finnish": "fi", "greek": "el",
        "hebrew": "iw", "thai": "th", "vietnamese": "vi", "indonesian": "id",
        "malay": "ms", "bengali": "bn", "urdu": "ur", "punjabi": "pa",
        "gujarati": "gu", "marathi": "mr", "tamil": "ta", "telugu": "te",
        "kannada": "kn", "malayalam": "ml", "nepali": "ne", "sinhala": "si",
        "burmese": "my", "khmer": "km", "lao": "lo", "mongolian": "mn",
        "ukrainian": "uk", "czech": "cs", "slovak": "sk", "hungarian": "hu",
        "romanian": "ro", "bulgarian": "bg", "croatian": "hr", "serbian": "sr",
        "catalan": "ca", "latvian": "lv", "lithuanian": "lt", "estonian": "et",
        "slovenian": "sl", "albanian": "sq", "macedonian": "mk", "icelandic": "is",
        "afrikaans": "af", "swahili": "sw", "zulu": "zu", "yoruba": "yo",
        "igbo": "ig", "hausa": "ha", "amharic": "am", "somali": "so",
        "persian": "fa", "farsi": "fa", "pashto": "ps", "azerbaijani": "az",
        "georgian": "ka", "armenian": "hy", "kazakh": "kk", "uzbek": "uz",
    }

    @staticmethod
    def sanitize_translation_input(user_input: str) -> tuple:
        """Deterministically extract (text_to_translate, target_language) from
        a raw user command, bypassing AI entity extraction errors.

        Handles:
          - translate hello to hindi
          - translate hello into hindi
          - translate hello in hindi
          - translate tussi jithe vi jaande o sirra karane into english
          - translate नमस्ते to french
          - translate hola                          (no target → default english)

        Also cleans up cases where the AI already extracted entities but
        accidentally included "to <lang>" / "into <lang>" inside the text field.

        Returns:
            (source_text: str, target_lang: str)
        """
        text = user_input.strip()

        # Remove leading "translate" keyword (case-insensitive)
        text = re.sub(r"^translate\s+", "", text, flags=re.IGNORECASE).strip()

        # Try each separator pattern — longest match wins (greedy on text side)
        # Only accept the split when the captured language token is a known
        # language name or a 2-letter BCP-47 code.  This prevents false splits
        # like "good morning to japanese" → text="good morning to", lang="japanese"
        # being confused with "good morning" → text="good", lang="morning".
        patterns = [
            r"^(.+?)\s+into\s+([a-zA-Z\-]+)\s*$",   # "into" — most specific
            r"^(.+?)\s+to\s+([a-zA-Z\-]+)\s*$",
            r"^(.+?)\s+in\s+([a-zA-Z\-]+)\s*$",
        ]
        for pattern in patterns:
            match = re.match(pattern, text, re.IGNORECASE | re.DOTALL)
            if match:
                source_text = match.group(1).strip()
                target_lang = match.group(2).strip().lower()
                # Only accept if target_lang is a recognised language name/code
                is_known_lang = (
                    target_lang in TranslationEngine.LANG_CODES
                    or (len(target_lang) == 2 and target_lang.isalpha())
                )
                if is_known_lang:
                    return source_text, target_lang

        # No separator found — translate to English by default
        return text.strip(), "english"

    @staticmethod
    def _resolve_lang_code(lang_name: str) -> str:
        """Convert a language name to its BCP-47 code. Falls back to the raw value."""
        return TranslationEngine.LANG_CODES.get(lang_name.lower().strip(), lang_name.lower().strip())

    @staticmethod
    def translate(text: str, target: str = "english") -> tuple:
        """Translate text to the target language.
        
        Returns:
            (translated_text, detected_lang_code)
            On failure: (error_message, None)
        """
        try:
            tl = TranslationEngine._resolve_lang_code(target)
            url = "https://translate.googleapis.com/translate_a/single"
            params = {
                "client": "gtx",
                "sl": "auto",   # auto-detect source language
                "tl": tl,
                "dt": "t",
                "q": text,
            }
            from core.http_service import CentralHTTPService
            session = CentralHTTPService.get_session()
            response = session.get(url, params=params, timeout=5)

            if response.status_code != 200:
                return "Translation failed, Boss.", None

            data = response.json()
            translated = "".join(item[0] for item in data[0] if item[0])

            # data[2] holds the detected source language code when available
            detected = data[2] if len(data) > 2 and data[2] else None

            return translated, detected

        except Exception:
            return "Translation system is currently unavailable, Boss.", None
