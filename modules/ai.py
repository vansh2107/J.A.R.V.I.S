import logging
import os
import json
import requests
from typing import Dict, Any, Optional

from core.personality import personality

class IntentRouter:
    """Uses Grok AI (xAI) or Groq to analyze user input and extract intent/entities."""
    
    @staticmethod
    def _get_ai_config():
        api_key = os.getenv("XAI_API_KEY")
        if not api_key: return None, None, None
        if api_key.startswith("gsk_"):
            return api_key, "https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile"
        return api_key, "https://api.x.ai/v1/chat/completions", "grok-beta"

    @staticmethod
    def _ollama_fallback(text: str, is_intent: bool = True):
        try:
            url = "http://localhost:11434/api/generate"
            if is_intent:
                prompt = f"Extract intent from: {text}. Return JSON."
                res = requests.post(url, json={"model": "tinyllama", "prompt": prompt, "stream": False}, timeout=10)
                if res.status_code == 200:
                    result = res.json().get("response", "").strip()
                    start = result.find("{")
                    end = result.rfind("}") + 1
                    if start != -1 and end != 0:
                        return json.loads(result[start:end])
            else:
                res = requests.post(url, json={"model": "tinyllama", "prompt": f"Respond concisely: {text}", "stream": False}, timeout=15)
                if res.status_code == 200:
                    return res.json().get("response", "").strip()
        except: pass
        return {"type": "fallback", "confidence": 0} if is_intent else "Local engine unavailable."

    @staticmethod
    def route(text: str, context: Optional[Dict] = None) -> Dict:
        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key: return {"type": "fallback", "confidence": 0}

        history_str = ""
        if context and context.get("history"):
            history_str = "Context from previous turns:\n"
            for turn in context["history"][-3:]:
                history_str += f"User: {turn['user']}\nJARVIS: {turn['jarvis']}\n"
        
        entities_str = ""
        if context and context.get("resolved_entities"):
            entities_str = f"Resolved Entities: {json.dumps(context['resolved_entities'])}"
            
        system_context_str = ""
        if context and context.get("system_context"):
            sys = context["system_context"]
            system_context_str = (
                f"Active App: {sys.get('active_app')}\n"
                f"Active Window: {sys.get('active_window')}\n"
                f"Browser Tab: {sys.get('browser_tab')}\n"
                f"Media: {sys.get('media_title')} ({sys.get('media_status')})\n"
                f"Workflow: {sys.get('workflow')}\n"
            )

        personality_instr = personality.get_instructions()
        system_prompt = (
            f"{personality_instr} "
            "You are an Intent Router for J.A.R.V.I.S. "
            "Analyze the user input and extract the intent. "
            "Use the provided history AND active system context to resolve references. "
            "Return ONLY JSON with: type (command/query/chat), intent, entities (dict), confidence (0-100), and reasoning."
        )

        prompt = f"{history_str}\n{entities_str}\n\nSYSTEM CONTEXT:\n{system_context_str}\n\nUser Input: {text}"
        
        try:
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0
            }
            response = requests.post(endpoint, headers=headers, json=payload, timeout=10)
            if response.status_code == 200:
                result = response.json()['choices'][0]['message']['content'].strip()
                start = result.find("{")
                end = result.rfind("}") + 1
                if start != -1 and end != 0:
                    return json.loads(result[start:end])
        except: pass
        return IntentRouter._ollama_fallback(text)

class ChatManager:
    """Handles conversational AI responses."""
    @staticmethod
    def generate_ai_response(text: str, context: Optional[Dict] = None) -> str:
        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key: return "API key missing."
        
        personality_instr = personality.get_instructions()
        system_msg = f"{personality_instr} You maintain continuity by remembering previous turns and the current system state."
        
        if context and context.get("system_context"):
            sys = context["system_context"]
            system_msg += f" Current State: App={sys.get('active_app')}, Workflow={sys.get('workflow')}, Media={sys.get('media_title')}."

        messages = [{"role": "system", "content": system_msg}]
        
        if context and context.get("history"):
            for turn in context["history"][-5:]:
                if turn.get("user"): messages.append({"role": "user", "content": turn["user"]})
                if turn.get("jarvis"): messages.append({"role": "assistant", "content": turn["jarvis"]})
        
        messages.append({"role": "user", "content": text})

        try:
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            payload = {
                "model": model,
                "messages": messages,
                "temperature": 0.7
            }
            response = requests.post(endpoint, headers=headers, json=payload, timeout=15)
            if response.status_code == 200:
                return response.json()['choices'][0]['message']['content'].strip()
        except: pass
        return IntentRouter._ollama_fallback(text, is_intent=False)
