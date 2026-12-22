import json
import logging
import os
from typing import Any, Dict, Optional

from core.http_service import CentralHTTPService
from utilities.colors import Colors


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
    def _ollama_fallback(text: str, is_intent: bool = True, output: Optional[Any] = None):
        """# NEW: Fallback to local Ollama if Groq/Grok limits reached."""
        try:
            from core.output import NullOutputSink

            sink = output if output is not None else NullOutputSink()
            sink.say("Local engine (Ollama) engaged...", Colors.YELLOW)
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
    def route(text: str, context: Optional[Dict] = None) -> Dict:
        """Sends input to AI and returns a structured JSON response with query detection.

        ``context`` (an ``_build_ai_context()``-shaped dict) supplies the
        recent conversation so references like "give me some examples" or
        "Ahmedabad" are resolved against the live thread instead of being
        misread as fresh commands or clarification questions.
        """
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

        from core.prompt_registry import PromptRegistry
        registry = PromptRegistry()
        prompt_meta = registry.get_prompt_meta("intent_router_prompt")
        system_message = prompt_meta.get("system_message", "You are an Intent Router for a JARVIS assistant.")
        prompt = registry.format_prompt(
            "intent_router_prompt",
            {"text": text},
            fallback_template="Analyze input: {text}"
        )

        # Conversation context: recent turns plus the last assistant-initiated
        # line (proactive check-ins), so pronouns and ellipses resolve.
        history_block = ""
        if context and (context.get("history") or context.get("assistant_only")):
            lines = []
            for turn in (context.get("history") or [])[-3:]:
                if turn.get("user"):
                    lines.append(f"User: {turn['user']}")
                if turn.get("jarvis"):
                    lines.append(f"JARVIS: {turn['jarvis']}")
            for line in (context.get("assistant_only") or [])[-2:]:
                if line:
                    lines.append(f"JARVIS: {line}")
            if lines:
                history_block = (
                    "Recent conversation (use it to resolve references and "
                    "values already given; do not treat a follow-up as a fresh "
                    "command, and never ask again for something already stated):\n"
                    + "\n".join(lines) + "\n\n"
                )

        try:
            # Multi-provider routing: NVIDIA (default) → Groq → xAI, with
            # automatic failover on rate limits / quota / outages.
            from core.ai_providers import chat_completion
            res_json = chat_completion(
                messages=[
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": history_block + prompt}
                ],
                temperature=0,
                # 20s, not 10s: the default NVIDIA model is a 550B MoE whose
                # time-to-first-token routinely exceeds 10s, so a tight timeout
                # made every command waste the full window before failing over
                # to Groq. 20s lets NVIDIA answer when it is healthy while
                # still bounding the worst case before failover.
                timeout=20,
            )

            if res_json is not None:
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
            else:
                return IntentRouter._ollama_fallback(text, is_intent=True)
        except Exception as e:
            logging.debug(f"AI routing failed: {e}")

        return {"type": "fallback", "confidence": 0}
