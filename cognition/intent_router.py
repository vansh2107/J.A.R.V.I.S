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

class IntentRouter:
    """Uses Grok AI (xAI) to analyze user input and extract intent/entities."""
    
    # OLLAMA_URL = "http://localhost:11434/api/generate" # Legacy TinyLlama
    XAI_ENDPOINT = "https://api.x.ai/v1/chat/completions"
    
    @staticmethod
    def _get_ai_config():
        """# NEW: Auto-detects if using Grok (xAI) or Groq based on key prefix."""
        api_key = os.getenv("XAI_API_KEY")
        if not api_key:
            return None, None, None
            
        if api_key.startswith("gsk_"):
            # It's a Groq key
            return api_key, "https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile"
        else:
            # Assume it's a Grok (xAI) key
            return api_key, "https://api.x.ai/v1/chat/completions", "grok-beta"

    @staticmethod
    def _ollama_fallback(text: str, is_intent: bool = True):
        """# NEW: Fallback to local Ollama if Groq/Grok limits reached."""
        try:
            import jarvis
            jarvis.jarvis_say("Local engine (Ollama) engaged...", Colors.YELLOW)
            url = "http://localhost:11434/api/generate"
            
            if is_intent:
                prompt = f"""
                [INST] You are an Intent Router for a JARVIS assistant. 
                Analyze the input and return ONLY a JSON object. 
                Types: "command", "query", "chat".
                Intents: "open_app", "play_song", "media_control", "system_action", "get_system_info", "get_weather", "information_query", "none".
                Query categories: "news", "social", "local", "general".
                Entities: app, song, platform, browser, info_type, location, query_text, query_category.
                Input: "{text}"
                Output: [/INST]
                """
                res = requests.post(url, json={"model": "tinyllama", "prompt": prompt, "stream": False}, timeout=10)
                if res.status_code == 200:
                    result = res.json().get("response", "").strip()
                    start = result.find("{")
                    end = result.rfind("}") + 1
                    if start != -1 and end != 0:
                        return json.loads(result[start:end])
            else:
                res = requests.post(url, json={"model": "tinyllama", "prompt": f"Respond very concisely to: {text}", "stream": False}, timeout=15)
                if res.status_code == 200:
                    return res.json().get("response", "").strip()
                    
        except Exception as e:
            logging.debug(f"Ollama fallback failed: {e}")
        
        return {"type": "fallback", "confidence": 0} if is_intent else "Local engine also unavailable, Boss."

    @staticmethod
    def route(text: str) -> Dict:
        """Sends input to AI and returns a structured JSON response with query detection."""
        # Use global rate limiter if available
        global_limiter = getattr(sys.modules[__name__], 'rate_limiter', None)
        if global_limiter:
            # Rough estimation: 1 word ~ 1.3 tokens
            estimated = int(len(text.split()) * 1.5) + 300 # + system prompt
            allowed, msg = global_limiter.check_limit(estimated)
            if not allowed:
                logging.warning(f"Rate Limiter: {msg}")
                return IntentRouter._ollama_fallback(text, is_intent=True)

        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            logging.error("AI API Key missing in .env")
            return {"type": "fallback", "confidence": 0}

        prompt = f"""
        Analyze the input and return ONLY a JSON object.
        
        CRITICAL: Distinguish between COMMANDS and QUERIES:
        - COMMANDS: System actions (open, close, play, pause, schedule, mute, etc.) → type: "command"
        - QUERIES: Information-seeking questions → type: "query"
        - CHAT: Conversational statements → type: "chat"
        
        Types: "command", "query", "chat"
        Intents: "open_app", "play_song", "media_control", "system_action", "get_system_info", "get_weather", "information_query", "none"
        Query Categories: "news", "social", "local", "general"
        Entities: app, song, platform, browser, info_type, location, query_text, query_category
        
        ADDITIONAL FIELDS for query type only:
        intent_type: classify the kind of answer needed:
          "real_time"   → needs live/current data (scores, prices, weather, elections, breaking news)
          "factual"     → stable correct answer (capital of France, definitions, historical facts)
          "explanation" → conceptual understanding (how does X work, what is black hole, explain Y)
          "entertainment" → content consumption (funny reels, lofi music, movie trailer, trending)
        open_platforms: true | false
          false = AI answer alone is sufficient (high-confidence factual queries)
          true  = open browser platforms after answering
        
        COMMAND Examples:
        Input: "open youtube"
        Output: {{"type": "command", "intent": "open_app", "entities": {{"app": "youtube"}}, "confidence": 100}}
        
        Input: "play amplifier on brave"
        Output: {{"type": "command", "intent": "play_song", "entities": {{"song": "amplifier", "platform": "youtube", "browser": "brave"}}, "confidence": 98}}
        
        Input: "close chrome"
        Output: {{"type": "command", "intent": "system_action", "entities": {{"action": "close", "app": "chrome"}}, "confidence": 100}}
        
        QUERY Examples:
        Input: "bengal elections 2026"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "real_time", "open_platforms": true, "entities": {{"query_text": "bengal elections 2026", "query_category": "news"}}, "confidence": 95}}
        
        Input: "most liked insta reel"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "entertainment", "open_platforms": true, "entities": {{"query_text": "most liked insta reel", "query_category": "social"}}, "confidence": 90}}
        
        Input: "petrol pumps near gota"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "real_time", "open_platforms": true, "entities": {{"query_text": "petrol pumps near gota", "query_category": "local", "location": "gota"}}, "confidence": 95}}
        
        Input: "what is black hole"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "explanation", "open_platforms": true, "entities": {{"query_text": "what is black hole", "query_category": "general"}}, "confidence": 90}}
        
        Input: "capital of france"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "factual", "open_platforms": false, "entities": {{"query_text": "capital of france", "query_category": "general"}}, "confidence": 97}}
        
        Input: "ipl score today"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "real_time", "open_platforms": true, "entities": {{"query_text": "ipl score today", "query_category": "news"}}, "confidence": 95}}
        
        Input: "best phone under 20k"
        Output: {{"type": "query", "intent": "information_query", "intent_type": "factual", "open_platforms": true, "entities": {{"query_text": "best phone under 20k", "query_category": "general"}}, "confidence": 92}}

        DATA ANALYSIS Examples:
        Input: "analyze sales.csv"
        Output: {{"type": "command", "intent": "analyze_data", "entities": {{"file": "sales.csv"}}, "confidence": 95}}

        Input: "analyze report.xlsx"
        Output: {{"type": "command", "intent": "analyze_data", "entities": {{"file": "report.xlsx"}}, "confidence": 95}}

        Input: "analyze data.csv"
        Output: {{"type": "command", "intent": "analyze_data", "entities": {{"file": "data.csv"}}, "confidence": 95}}

        TRANSLATION Examples:
        Input: "translate hello to hindi"
        Output: {{"type": "command", "intent": "translate", "entities": {{"text": "hello", "target_language": "hindi"}}, "confidence": 95}}

        Input: "translate hola to english"
        Output: {{"type": "command", "intent": "translate", "entities": {{"text": "hola", "target_language": "english"}}, "confidence": 95}}

        Input: "translate bonjour"
        Output: {{"type": "command", "intent": "translate", "entities": {{"text": "bonjour"}}, "confidence": 90}}

        Input: "translate नमस्ते to french"
        Output: {{"type": "command", "intent": "translate", "entities": {{"text": "नमस्ते", "target_language": "french"}}, "confidence": 95}}

        SCREENSHOT Examples:
        Input: "take screenshot"
        Output: {{"type": "command", "intent": "screenshot", "entities": {{}}, "confidence": 98}}

        Input: "capture screen"
        Output: {{"type": "command", "intent": "screenshot", "entities": {{}}, "confidence": 98}}

        Input: "screenshot this"
        Output: {{"type": "command", "intent": "screenshot", "entities": {{}}, "confidence": 98}}

        Input: "take a screenshot"
        Output: {{"type": "command", "intent": "screenshot", "entities": {{}}, "confidence": 98}}

        Input: "{text}"
        Output:
        """
        
        try:
            # # UPDATED: Dynamic AI Routing
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "You are an Intent Router for a JARVIS assistant. Distinguish between commands (system actions) and queries (information-seeking). Return ONLY valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0
            }
            
            response = requests.post(endpoint, headers=headers, json=payload, timeout=10)
            
            if response.status_code == 200:
                res_json = response.json()
                # Record usage
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                result = res_json['choices'][0]['message']['content'].strip()
                # Extract JSON if model adds extra text
                start = result.find("{")
                end = result.rfind("}") + 1
                if start != -1 and end != 0:
                    return json.loads(result[start:end])
            elif response.status_code == 429:
                return IntentRouter._ollama_fallback(text, is_intent=True)
            else:
                logging.error(f"AI API Error ({response.status_code}): {response.text}")
        except Exception as e:
            logging.debug(f"AI routing failed: {e}")
            
        return {"type": "fallback", "confidence": 0}
