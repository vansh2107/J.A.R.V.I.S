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

class ChatManager:
    """# UPDATED: Handles conversational logic with AI Generation."""
    
    @staticmethod
    def get_fast_response(text: str) -> Optional[str]:
        """# NEW: Instant response for simple greetings/status without AI."""
        text = text.lower().strip()
        
        intent_map = {
            "greeting": (["hi", "hello", "hey", "greetings"], ["Hello! How can I help you today?", "Greetings!", "At your service, Boss."]),
            "status": (["how are you", "status"], ["I'm functioning at 100% capacity.", "All systems nominal.", "Optimized and ready."]),
            "help": (["help", "what can you do"], ["I can play songs, open apps, and control your system."])
        }
        
        for intent, (keywords, res_list) in intent_map.items():
            is_match = False
            for kw in keywords:
                # Matches if exactly the keyword OR keyword + short tail (e.g. "hello jarvis")
                if text == kw or (text.startswith(kw) and len(text.split()) <= 3):
                    is_match = True
                    break
            
            if is_match:
                import random
                return random.choice(res_list)
        return None

    @staticmethod
    def get_response(text: str, context: str) -> str:
        # 1. Try fast path first
        fast_res = ChatManager.get_fast_response(text)
        if fast_res: return fast_res
        
        # 2. AI Fallback (search is now handled upstream in handle_command)
        return ChatManager.generate_ai_response(text)

    @staticmethod
    def generate_ai_response(text: str, context: Optional[Dict] = None) -> str:
        """# NEW: Uses detected AI provider to generate a response."""
        from cognition.intent_router import IntentRouter
        from trust.rate_limiter import get_rate_limiter
        global_limiter = get_rate_limiter()
        if global_limiter:
            estimated = int(len(text.split()) * 1.5) + 100
            allowed, msg = global_limiter.check_limit(estimated)
            if not allowed:
                return IntentRouter._ollama_fallback(text, is_intent=False)

        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            return "My apologies, Boss, but the AI API key is missing."

        try:
            # Build system message with memory context
            system_content = (
                "You are JARVIS, a helpful, professional AI assistant. "
                "Answer every question directly and confidently. "
                "If you lack exact current real-time data, state what is missing honestly "
                "and provide your best factual estimate without hallucinating. Always be useful."
            )

            # Inject memory summary if provided
            if context and context.get("memory_summary"):
                system_content += f" Context about the user: {context['memory_summary']}."

            # Inject recent system events (task deletions, etc.)
            if context and context.get("recent_events"):
                system_content += f" Recent events: {context['recent_events']}."

            # Inject VERONICA's behavioral personality augment if available
            try:
                from veronica.di import container as _v_container
                from veronica.interfaces import IBehavioralEngine as _v_IBehavioralEngine
                import asyncio as _asyncio
                from core.loop_manager import CentralLoopManager
                _v_behavior = _v_container.resolve(_v_IBehavioralEngine)
                if _v_behavior:
                    _v_augment = None
                    try:
                        # Thread-safely query event loop of the VERONICA cognitive thread
                        _v_loop = CentralLoopManager.get_loop()
                        if _v_loop and _v_loop.is_running():
                            _v_fut = _asyncio.run_coroutine_threadsafe(_v_behavior.generate_prompt_augment(), _v_loop)
                            _v_augment = _v_fut.result(timeout=0.6)
                    except Exception:
                        pass

                    if _v_augment:
                        system_content += f" {_v_augment}"
            except Exception:
                pass

            messages = [{"role": "system", "content": system_content}]

            # Inject conversation history
            if context and context.get("history"):
                for turn in context["history"][-6:]:
                    if turn.get("user"):
                        messages.append({"role": "user", "content": turn["user"]})
                    if turn.get("jarvis"):
                        messages.append({"role": "assistant", "content": turn["jarvis"]})

            messages.append({"role": "user", "content": text})

            # # UPDATED: Dynamic AI Generation
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": messages,
                "temperature": 0.7
            }
            
            from core.http_service import CentralHTTPService
            response = CentralHTTPService.post(endpoint, headers=headers, json=payload, timeout=15)
            
            if response.status_code == 200:
                res_json = response.json()
                # Record usage
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                full_res = res_json['choices'][0]['message']['content'].strip()
                if full_res.startswith("JARVIS:"):
                    full_res = full_res.replace("JARVIS:", "", 1).strip()
                return full_res
            elif response.status_code == 429:
                return IntentRouter._ollama_fallback(text, is_intent=False)
            else:
                logging.error(f"AI API Error ({response.status_code}): {response.text}")
        except Exception as e:
            logging.debug(f"AI Generation failed: {e}")
        return "I'm online, but my brain (AI) is having trouble connecting. Check your API key or endpoint."
