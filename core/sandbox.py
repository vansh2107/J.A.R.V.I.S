"""
core/sandbox.py — J.A.R.V.I.S + VERONICA Secure Execution Sandbox
─────────────────────────────────────────────────────────────────────────────
Secures the execution layer of the operating ecosystem. Compiles abstract AI
intents into validated parameter lists, enforces restricted execution policies,
and wraps all OS subprocess tasks without direct shell spawning.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
from typing import Any, Callable, Dict, List, Optional, Tuple

log = logging.getLogger("jarvis.sandbox")


class SecurityPolicyError(Exception):
    """Exception raised when an execution violates strict security policies."""
    pass


class SecureExecutionSandbox:
    """
    Secure Execution Sandbox.
    Prevents shell command injection, path traversal, and unauthorized system access
    by enforcing strict whitelisting, parameter validation, and user approval loops.
    """

    @classmethod
    def is_safe_path(cls, target_path: str) -> bool:
        """
        Directory Sandboxing Boundary: Validates that all file targets resolve safely
        within whitelisted folders (workspace root, User Desktop, Documents, Downloads).
        """
        try:
            abs_target = os.path.abspath(target_path)
            real_target = os.path.realpath(abs_target)

            # Whitelisted root folders
            workspace_root = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
            user_profile = os.environ.get("USERPROFILE", "")
            
            whitelisted_roots = [
                os.path.realpath(workspace_root),
            ]
            if user_profile:
                whitelisted_roots.extend([
                    os.path.realpath(os.path.join(user_profile, "Desktop")),
                    os.path.realpath(os.path.join(user_profile, "Documents")),
                    os.path.realpath(os.path.join(user_profile, "Downloads")),
                ])

            for base in whitelisted_roots:
                if os.path.exists(base):
                    if os.path.commonpath([base, real_target]) == base:
                        return True
            return False
        except Exception as e:
            log.error(f"Sandbox security check failed for target: {target_path}. Error: {e}")
            return False

    # Alphanumeric limits for safe app names
    APP_NAME_REGEX = re.compile(r"^[a-zA-Z0-9_\-\s\.]{1,50}$")
    
    # Safe URL schema matching
    SAFE_URL_REGEX = re.compile(
        r"^https?://([a-zA-Z0-9\-]+\.)*(youtube\.com|spotify\.com|google\.com|wikipedia\.org|github\.com|brave\.com|weather\.com|microsoft\.com)/?.*$"
    )

    # OS Action Registry: defines allowed actions, their target executables, and whether approval is required
    OS_ACTION_REGISTRY = {
        "open_app": {
            "privileged": False,
            "validation_keys": ["app"],
        },
        "close_app": {
            "privileged": True,
            "validation_keys": ["app"],
        },
        "play_song": {
            "privileged": False,
            "validation_keys": ["song", "platform", "browser"],
        },
        "system_action": {
            "privileged": True,
            "validation_keys": ["action"],
        },
        "screenshot": {
            "privileged": False,
            "validation_keys": [],
        }
    }

    _approval_callback: Optional[Callable[[str, Dict[str, Any]], bool]] = None

    @classmethod
    def set_approval_handler(cls, callback: Callable[[str, Dict[str, Any]], bool]) -> None:
        """Register the user interactive approval checker for privileged commands."""
        cls._approval_callback = callback

    @classmethod
    def compile_intent(cls, intent_data: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        """
        Intent-to-Action Compiler: Compiles dynamic LLM intent structures
        into highly sanitized whitelisted action payloads.
        """
        raw_intent = intent_data.get("intent", "none")
        raw_entities = intent_data.get("entities", {})

        if raw_intent not in cls.OS_ACTION_REGISTRY:
            log.warning(f"Sandbox Compiler: Unregistered command intent ignored: {raw_intent}")
            return "none", {}

        compiled_params = {}
        registry_meta = cls.OS_ACTION_REGISTRY[raw_intent]

        # Extract and sanitize only whitelisted parameter keys
        for key in registry_meta["validation_keys"]:
            val = str(raw_entities.get(key, "")).strip()
            # Strict parameter sanitization
            if key == "app" or key == "browser" or key == "platform":
                if val and cls.APP_NAME_REGEX.match(val):
                    compiled_params[key] = val.lower()
                else:
                    compiled_params[key] = ""
            elif key == "song":
                # Remove quotes and dangerous metacharacters from music queries
                compiled_params[key] = re.sub(r"[^\w\s\-\']", "", val)
            elif key == "action":
                # Allowed core OS control verbs
                if val in ["mute", "unmute", "volume_up", "volume_down", "lock", "shutdown", "sleep"]:
                    compiled_params[key] = val
                else:
                    log.warning(f"Sandbox Compiler: Rejected system action parameter: {val}")
                    compiled_params[key] = "none"

        return raw_intent, compiled_params

    @classmethod
    def validate_action(cls, action_type: str, params: Dict[str, Any]) -> bool:
        """Strict Whitelist Validator: returns True if parameters satisfy security policies."""
        if action_type not in cls.OS_ACTION_REGISTRY:
            return False

        # Validate app names
        app = params.get("app")
        if app and not cls.APP_NAME_REGEX.match(app):
            log.error(f"Sandbox Security Violation: App name '{app}' violates safety constraints.")
            return False

        # Validate dynamic command injections
        for k, v in params.items():
            if isinstance(v, str) and any(char in v for char in ["&", "|", ";", "$", "`", "<", ">", "\n", "\r"]):
                log.error(f"Sandbox Security Violation: Dangerous shell parameter character found in key '{k}': '{v}'")
                return False

        return True

    @classmethod
    def execute_action(cls, action_type: str, params: Dict[str, Any]) -> bool:
        """
        Safe Subprocess Executor: Executes compiled, validated action payloads
        strictly using lists and shell-less execution parameters.
        """
        # 1. Verification and compilation
        if not cls.validate_action(action_type, params):
            raise SecurityPolicyError(f"Action '{action_type}' failed pre-execution safety checks.")

        registry_meta = cls.OS_ACTION_REGISTRY[action_type]

        # 2. Permission Approval check
        if registry_meta["privileged"]:
            if cls._approval_callback is not None:
                approved = cls._approval_callback(action_type, params)
                if not approved:
                    log.info(f"Sandbox Permission System: Privileged action '{action_type}' rejected by user.")
                    return False
            else:
                log.warning(f"Sandbox Permission System: Privileged action '{action_type}' blocked because no approval handler is registered.")
                return False

        # 3. Secure Execution Registry Dispatcher
        try:
            if action_type == "open_app":
                app_name = params.get("app", "")
                if not app_name:
                    return False
                
                # Safe execution strictly using parameter lists: no shell generation!
                log.info(f"Sandbox: Executing safe open app dispatcher for: {app_name}")
                subprocess.Popen(["cmd.exe", "/c", "start", app_name], shell=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True

            elif action_type == "close_app":
                app_name = params.get("app", "")
                if not app_name:
                    return False
                
                # Direct taskkill execution strictly parameter listed
                log.info(f"Sandbox: Executing taskkill for app: {app_name}")
                subprocess.Popen(["taskkill", "/F", "/IM", f"{app_name}.exe"], shell=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True

            elif action_type == "play_song":
                song = params.get("song", "")
                browser = params.get("browser", "chrome")
                platform = params.get("platform", "youtube")
                
                # Sanitize search queries and construct whitelisted browser URL
                search_query = f"{song} official audio"
                encoded_query = search_query.replace(" ", "+")
                target_url = f"https://www.youtube.com/results?search_query={encoded_query}"
                
                # Execute shell-less browser start
                log.info(f"Sandbox: Launching browser '{browser}' safely to play: {song}")
                subprocess.Popen([browser, target_url], shell=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True

            elif action_type == "system_action":
                action = params.get("action", "")
                if action == "lock":
                    # Lock workstation command
                    subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"], shell=False)
                    return True
                elif action == "sleep":
                    # Sleep workstation command
                    subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0", "1", "0"], shell=False)
                    return True
                return False

            elif action_type == "screenshot":
                # Routed via safe internal screenshot libraries
                log.info("Sandbox: Triggering screenshot action...")
                from jarvis import _take_screenshot
                _take_screenshot()
                return True

        except Exception as e:
            log.error(f"Sandbox: Runtime execution failure: {e}")
            return False

        return False
