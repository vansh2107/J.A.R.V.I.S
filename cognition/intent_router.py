import os
import json
import time
import re
import sys
import logging
from core.http_service import CentralHTTPService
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
            
            fallback_model = os.getenv("OLLAMA_FALLBACK_MODEL", "tinyllama")
            if is_intent:
                from core.prompt_registry import PromptRegistry
                registry = PromptRegistry()
                prompt = registry.format_prompt(
                    "ollama_fallback_prompt",
                    {"text": text},
                    fallback_template="[INST] You are an Intent Router for a JARVIS assistant. Input: \"{text}\" [/INST]"
                )
                res = CentralHTTPService.post(url, json={"model": fallback_model, "prompt": prompt, "stream": False}, timeout=10)
                if res.status_code == 200:
                    result = res.json().get("response", "").strip()
                    start = result.find("{")
                    end = result.rfind("}") + 1
                    if start != -1 and end != 0:
                        return json.loads(result[start:end])
            else:
                res = CentralHTTPService.post(url, json={"model": fallback_model, "prompt": f"Respond very concisely to: {text}", "stream": False}, timeout=15)
                if res.status_code == 200:
                    return res.json().get("response", "").strip()
                    
        except Exception as e:
            logging.debug(f"Ollama fallback failed: {e}")
        
        return {"type": "fallback", "confidence": 0} if is_intent else "Local engine also unavailable, Boss."

    @staticmethod
    def route(text: str) -> Dict:
        """Sends input to AI and returns a structured JSON response with query detection."""
        # Use global rate limiter if available
        from trust.rate_limiter import get_rate_limiter
        global_limiter = get_rate_limiter()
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

        from core.prompt_registry import PromptRegistry
        registry = PromptRegistry()
        prompt_meta = registry.get_prompt_meta("intent_router_prompt")
        system_message = prompt_meta.get("system_message", "You are an Intent Router for a JARVIS assistant.")
        prompt = registry.format_prompt(
            "intent_router_prompt",
            {"text": text},
            fallback_template="Analyze input: {text}"
        )
        
        try:
            # # UPDATED: Dynamic AI Routing
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0
            }
            
            response = CentralHTTPService.post(endpoint, headers=headers, json=payload, timeout=10)
            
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
