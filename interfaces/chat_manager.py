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
        """# NEW: Instant response for simple greetings/status without AI.

        Whole-utterance matching only: a greeting prefix used to claim any
        short sentence ("hey jarvis which model should i use" starts with
        "hey"), replacing a real question with canned boilerplate.
        """
        text = text.lower().strip().rstrip("?.!")
        # Strip a leading wake word so "hey jarvis" is still a bare greeting;
        # a wake word alone ("hey jarvis") collapses to the bare greeting.
        text = re.sub(r"^(?:hey|hi|hello|ok|okay)\s+jarvis\b[, ]*", "", text).strip()
        if not text:
            text = "hi"

        intent_map = {
            "greeting": (["hi", "hello", "hey", "greetings", "yo", "hi jarvis", "hello jarvis"],
                         ["Hello! How can I help you today?", "Greetings!", "At your service, Boss."]),
            "status": (["how are you", "status", "how are you doing", "how's it going", "how is it going"],
                       ["I'm functioning at 100% capacity.", "All systems nominal.", "Optimized and ready."]),
            "help": (["help", "what can you do"], ["I can play songs, open apps, and control your system."])
        }

        for intent, (keywords, res_list) in intent_map.items():
            if text in keywords:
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

        try:
            # Build system message with memory context
            system_content = (
                "You are JARVIS, a helpful, professional AI assistant. "
                "Answer every question directly and confidently. "
                "If you lack exact current real-time data, state what is missing honestly "
                "and provide your best factual estimate without hallucinating. Always be useful. "
                "The conversation history below includes YOUR previous messages, including "
                "proactive check-ins you initiated. Short or ambiguous messages ("
                "\"you\", \"why\", \"that\", \"okay\", \"fix yourself\", \"do that\") are replies "
                "to your most recent message: interpret them in that context instead of "
                "resetting to a generic greeting. If the referent is genuinely unclear even "
                "with the history, ask one brief natural clarification. "
                "When the user tells you to fix or check yourself, that refers to your own "
                "recently discussed problems — respond about your own state, and only claim "
                "you did something if it was actually done."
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

            # Inject conversation history. Turns are recorded as pairs, but a
            # proactive line ("Still here, Boss...") has no user turn — emit
            # assistant-only turns too, or the thread the user is replying to
            # is invisible and short replies get generic greetings.
            if context and context.get("history"):
                for turn in context["history"][-8:]:
                    user_txt = (turn.get("user") or "").strip()
                    jarvis_txt = (turn.get("jarvis") or "").strip()
                    if user_txt:
                        messages.append({"role": "user", "content": user_txt})
                    if jarvis_txt:
                        messages.append({"role": "assistant", "content": jarvis_txt})

            # Assistant-initiated lines with no user turn (proactive check-ins)
            # are carried separately so they still anchor short replies.
            if context and context.get("assistant_only"):
                for line in context["assistant_only"][-3:]:
                    if line:
                        messages.append({"role": "assistant", "content": line})

            messages.append({"role": "user", "content": text})

            # Multi-provider routing with automatic failover (NVIDIA → Groq → xAI).
            from core.ai_providers import chat_completion
            res_json = chat_completion(messages=messages, temperature=0.7, timeout=15)

            if res_json is not None:
                # Record usage
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                full_res = res_json['choices'][0]['message']['content'].strip()
                if full_res.startswith("JARVIS:"):
                    full_res = full_res.replace("JARVIS:", "", 1).strip()
                return full_res

            # Every provider failed — fall back to local engine
            return IntentRouter._ollama_fallback(text, is_intent=False)
        except Exception as e:
            logging.debug(f"AI Generation failed: {e}")
        return "I'm online, but my brain (AI) is having trouble connecting. Check your API key or endpoint."
