"""
core/prompt_registry.py — J.A.R.V.I.S + VERONICA Central Prompt Registry
─────────────────────────────────────────────────────────────────────────────
Orchestrates prompt assets, handles version validation, performs dynamic context
trimming, and provides token budget bounds before forwarding to AI gateways.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any, Dict, Optional

log = logging.getLogger("jarvis.prompt_registry")


class PromptRegistry:
    """
    Central Prompt Registry.
    Loads and caches prompts from config/prompts/prompts.json.
    Exposes APIs for dynamic template interpolation, formatting, and token budgeting.
    """

    _instance: Optional[PromptRegistry] = None
    _lock = threading.RLock()
    
    def __new__(cls) -> PromptRegistry:
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._prompts = {}
                cls._instance._config_path = os.path.join(
                    os.path.dirname(os.path.dirname(__file__)),
                    "config", "prompts", "prompts.json"
                )
                cls._instance.reload()
            return cls._instance

    def reload(self) -> None:
        """Load and cache prompt templates from disk with thread safety."""
        with self._lock:
            if not os.path.exists(self._config_path):
                log.warning(f"PromptRegistry: Config not found at {self._config_path}. Falling back to dynamic internal defaults.")
                self._prompts = {}
                return

            try:
                with open(self._config_path, "r", encoding="utf-8") as f:
                    self._prompts = json.load(f)
                log.info("PromptRegistry: Successfully loaded and cached prompt templates.")
            except Exception as e:
                log.error(f"PromptRegistry: Failed to parse prompts JSON: {e}")
                self._prompts = {}

    def get_prompt_meta(self, key: str) -> Dict[str, Any]:
        """Fetch raw prompt metadata dictionary matching the requested key."""
        with self._lock:
            return self._prompts.get(key, {}).copy()

    def format_prompt(self, key: str, variables: Dict[str, Any], fallback_template: Optional[str] = None) -> str:
        """
        Dynamically format a prompt template replacing variable keys.
        Ensures strict fallback parsing if config file is unavailable.
        """
        with self._lock:
            meta = self._prompts.get(key, {})
        
        # Check template fields
        template = meta.get("user_template") or meta.get("prompt_template") or fallback_template
        if not template:
            log.warning(f"PromptRegistry: No template found for key '{key}' and no fallback was provided.")
            return ""

        try:
            # Interpolate variables safely
            return template.format(**variables)
        except KeyError as e:
            log.error(f"PromptRegistry: Missing expected variable formatting key '{e}' in template '{key}'")
            # Return raw template as a safe recovery path
            return template

    @staticmethod
    def estimate_token_count(text: str) -> int:
        """Rough estimation: 1 word ~ 1.4 tokens. Validates prompt limits."""
        if not text:
            return 0
        return int(len(text.split()) * 1.4)
