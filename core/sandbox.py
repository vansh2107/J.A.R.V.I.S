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
from typing import Any, Callable, Dict, Optional, Tuple

log = logging.getLogger("jarvis.sandbox")


class SecurityPolicyError(Exception):
    """Exception raised when an execution violates strict security policies."""
    pass


class BrowserLaunchValidator:
    """
    Validates web URLs and browser targets to prevent protocol abuse,
    command injection, and arbitrary shell execution.
    """

    # Characters that let a URL break out of a command and run something
    # else. `&` is deliberately absent: it is the query separator in a
    # perfectly ordinary URL, and blocking it rejected every multi-parameter
    # link (Google searches, YouTube watch URLs, and so on).
    _DANGEROUS_CHARS = ("|", ";", "$", "`", "<", ">", "\n", "\r")

    @staticmethod
    def validate_url(url: str) -> Tuple[bool, Optional[str]]:
        """
        Parses and validates a URL for safety.
        Returns (is_safe, error_reason).
        """
        # Parse first, so the checks below apply to the URL's parts rather
        # than to its raw text.
        import urllib.parse
        from urllib.parse import urlparse
        try:
            parsed = urlparse(url)
        except Exception as e:
            return False, f"Malformed URL: {e}"

        # Check scheme
        scheme = parsed.scheme.lower()
        if not scheme:
            return False, "Missing URL scheme."

        allowed_schemes = {"http", "https", "mailto"}
        if scheme not in allowed_schemes:
            return False, f"Blocked protocol scheme '{scheme}:'."

        # The scheme, host, and path must not carry shell metacharacters.
        # The query string is exempt from the `&` check (it is a separator)
        # but is still checked for the characters that would start a command.
        structural = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        if any(char in structural for char in BrowserLaunchValidator._DANGEROUS_CHARS):
            return False, "URL contains dangerous shell metacharacters."

        if any(char in (parsed.query or "") for char in BrowserLaunchValidator._DANGEROUS_CHARS):
            return False, "URL contains dangerous shell metacharacters."

        # Check hostname format
        hostname = parsed.hostname
        if hostname:
            # Check for invalid characters in hostname
            if not re.match(r"^[a-zA-Z0-9\-\._]+$", hostname):
                return False, f"Invalid hostname format: '{hostname}'."
        else:
            if scheme != "mailto":
                return False, "URL is missing a hostname."

        # Check for command injection in decoded URL string
        try:
            decoded_url = urllib.parse.unquote(url)
            if any(char in decoded_url for char in BrowserLaunchValidator._DANGEROUS_CHARS):
                return False, "URL contains encoded shell metacharacters."
        except Exception:
            pass

        return True, None


class SecureExecutionSandbox:
    """
    Secure Execution Sandbox.
    Prevents shell command injection, path traversal, and unauthorized system access
    by enforcing strict whitelisting, parameter validation, and user approval loops.
    """

    # Execution Policies
    OPEN_APP_POLICY = "OPEN_APP_POLICY"
    FILE_READ_POLICY = "FILE_READ_POLICY"
    SCRIPT_EXECUTION_POLICY = "SCRIPT_EXECUTION_POLICY"
    SYSTEM_COMMAND_POLICY = "SYSTEM_COMMAND_POLICY"
    FOLDER_OPEN_POLICY = "FOLDER_OPEN_POLICY"
    URL_EXECUTION_POLICY = "URL_EXECUTION_POLICY"
    FILE_EXECUTION_POLICY = "FILE_EXECUTION_POLICY"

    # Policies & Whitelisted Zones mapping
    POLICY_ALLOWED_ZONES = {
        "OPEN_APP_POLICY": [
            "WORKSPACE_ROOT",
            "SYSTEM_PROGRAM_FILES",
            "SYSTEM_PROGRAM_FILES_X86",
            "USER_APPDATA_LOCAL",
            "USER_APPDATA_ROAMING",
            "USER_APPDATA_PROGRAMS",
            "START_MENU_SYSTEM",
            "START_MENU_USER",
            "USER_DESKTOP",
            "PUBLIC_DESKTOP",
            "SYSTEM_WINDOWS",
        ],
        "FOLDER_OPEN_POLICY": [
            "WORKSPACE_ROOT",
            "SYSTEM_PROGRAM_FILES",
            "SYSTEM_PROGRAM_FILES_X86",
            "USER_APPDATA_LOCAL",
            "USER_APPDATA_ROAMING",
            "USER_APPDATA_PROGRAMS",
            "USER_DESKTOP",
            "PUBLIC_DESKTOP",
            "USER_DOCUMENTS",
            "USER_DOWNLOADS",
        ],
        "FILE_READ_POLICY": [
            "WORKSPACE_ROOT",
            "USER_DESKTOP",
            "PUBLIC_DESKTOP",
            "USER_DOCUMENTS",
            "USER_DOWNLOADS",
        ],
        "FILE_EXECUTION_POLICY": [
            "WORKSPACE_ROOT",
            "USER_DESKTOP",
            "PUBLIC_DESKTOP",
            "USER_DOCUMENTS",
            "USER_DOWNLOADS",
        ],
        "URL_EXECUTION_POLICY": [
            "SYSTEM_URI",
        ],
        "SCRIPT_EXECUTION_POLICY": [
            "WORKSPACE_ROOT",
        ],
        "SYSTEM_COMMAND_POLICY": [
            "SYSTEM_WINDOWS",
        ]
    }

    # Safe System commands whitelisted in Windows directory
    SYSTEM_COMMAND_WHITELIST = {
        "rundll32.exe",
        "taskkill.exe",
        "calc.exe",
        "notepad.exe",
        "mspaint.exe",
        "explorer.exe",
        "taskmgr.exe",
        "control.exe",
    }

    @classmethod
    def _resolve_known_user_folder(cls, user_profile: str, folder: str) -> str:
        """Resolve a known Windows user folder, honouring OneDrive redirection.

        Windows often redirects Desktop/Documents/Downloads into
        ``<USERPROFILE>\\OneDrive\\<Folder>``. The legacy
        ``USERPROFILE\\<Folder>`` path then does not exist and the trust-zone
        check silently skips it, denying legitimate saves to the user's own
        Desktop. Prefer the plain path when it exists, then the OneDrive
        locations, and finally the plain path so the zone list stays stable.
        """
        if not user_profile or not folder:
            return ""
        plain = os.path.join(user_profile, folder)
        candidates = [plain]
        for env_key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
            root = os.environ.get(env_key, "")
            if root:
                candidates.append(os.path.join(root, folder))
        candidates.append(os.path.join(user_profile, "OneDrive", folder))
        for candidate in candidates:
            if os.path.exists(candidate):
                return candidate
        return plain

    @classmethod
    def _resolve_trust_zones(cls) -> Dict[str, str]:
        user_profile = os.environ.get("USERPROFILE", "")
        app_data = os.environ.get("AppData", "")
        local_app_data = os.environ.get("LocalAppData", "")
        program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        program_data = os.environ.get("ProgramData", r"C:\ProgramData")
        public_profile = os.environ.get("Public", r"C:\Users\Public")

        workspace_root = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))

        zones = {
            "WORKSPACE_ROOT": workspace_root,
            "SYSTEM_PROGRAM_FILES": program_files,
            "SYSTEM_PROGRAM_FILES_X86": program_files_x86,
            "USER_APPDATA_LOCAL": local_app_data,
            "USER_APPDATA_ROAMING": app_data,
            "USER_APPDATA_PROGRAMS": os.path.join(local_app_data, "Programs") if local_app_data else "",
            "START_MENU_SYSTEM": os.path.join(program_data, r"Microsoft\Windows\Start Menu\Programs") if program_data else "",
            "START_MENU_USER": os.path.join(app_data, r"Microsoft\Windows\Start Menu\Programs") if app_data else "",
            "USER_DESKTOP": cls._resolve_known_user_folder(user_profile, "Desktop"),
            "PUBLIC_DESKTOP": os.path.join(public_profile, "Desktop") if public_profile else "",
            "USER_DOCUMENTS": cls._resolve_known_user_folder(user_profile, "Documents"),
            "USER_DOWNLOADS": cls._resolve_known_user_folder(user_profile, "Downloads"),
        }

        resolved_zones = {}
        for name, path in zones.items():
            if path:
                resolved_zones[name] = os.path.realpath(os.path.abspath(path))
        return resolved_zones

    @classmethod
    def _resolve_shortcut_target(cls, lnk_path: str) -> Optional[str]:
        """Resolves target of a Windows .lnk shortcut file."""
        try:
            import win32com.client
            shell = win32com.client.Dispatch("WScript.Shell")
            shortcut = shell.CreateShortCut(lnk_path)
            return shortcut.TargetPath
        except Exception as e:
            log.warning(f"Sandbox: Shortcut resolver error for {lnk_path}: {e}")
            return None

    @classmethod
    def _log_sandbox_result(
        cls,
        policy: str,
        resolved_path: str,
        trust_zone: str,
        classification: str,
        validation: str,
        reason: Optional[str] = None
    ) -> None:
        """Structured debug logging matching output requirements."""
        zone_display_names = {
            "USER_APPDATA_LOCAL": "USER_APPDATA",
            "USER_APPDATA_ROAMING": "USER_APPDATA",
            "USER_APPDATA_PROGRAMS": "USER_APPDATA",
            "START_MENU_SYSTEM": "START_MENU",
            "START_MENU_USER": "START_MENU",
            "USER_DESKTOP": "USER_DESKTOP",
            "PUBLIC_DESKTOP": "USER_DESKTOP",
            "SYSTEM_PROGRAM_FILES": "PROGRAM_FILES",
            "SYSTEM_PROGRAM_FILES_X86": "PROGRAM_FILES",
        }
        display_zone = zone_display_names.get(trust_zone, trust_zone)

        log_msg = (
            f"\n[Sandbox]\n"
            f"Policy: {policy}\n"
            f"Resolved Path: {resolved_path}\n"
            f"Trust Zone: {display_zone}\n"
            f"Classification: {classification}\n"
            f"Validation: {validation}"
        )
        if reason:
            log_msg += f"\nRejection Reason: {reason}"
        
        log.info(log_msg)
        print(log_msg)

    @classmethod
    def is_safe_path(cls, target_path: str, policy: Optional[str] = None) -> bool:
        """
        Context-Aware Path Validation: Validates that all file targets resolve safely
        using trust zones and execution policy rules.
        """
        try:
            # Check for URLs
            if target_path.lower().startswith(("http://", "https://", "mailto:")):
                if not policy:
                    policy = cls.URL_EXECUTION_POLICY
                if policy == cls.URL_EXECUTION_POLICY:
                    is_safe, reason = BrowserLaunchValidator.validate_url(target_path)
                    if is_safe:
                        cls._log_sandbox_result(
                            policy=policy,
                            resolved_path=target_path,
                            trust_zone="SYSTEM_URI",
                            classification="URL",
                            validation="PASSED"
                        )
                        return True
                    else:
                        cls._log_sandbox_result(
                            policy=policy,
                            resolved_path=target_path,
                            trust_zone="NONE",
                            classification="URL",
                            validation="FAILED",
                            reason=reason
                        )
                        return False

            # Check for Windows URI / Shell apps that are not file paths
            if target_path.lower().startswith(("shell:", "ms-", "microsoft.")):
                if not policy:
                    policy = cls.OPEN_APP_POLICY
                if policy == cls.OPEN_APP_POLICY:
                    cls._log_sandbox_result(
                        policy=policy,
                        resolved_path=target_path,
                        trust_zone="SYSTEM_URI",
                        classification="UWP_URI",
                        validation="PASSED"
                    )
                    return True

            # Normalize target path canonicalization
            abs_target = os.path.abspath(target_path)
            real_target = os.path.realpath(abs_target)

            # Auto-detect policy if not provided
            if not policy:
                if os.path.isdir(real_target):
                    policy = cls.FOLDER_OPEN_POLICY
                elif real_target.lower().endswith(('.exe', '.com', '.bat', '.cmd', '.msi', '.lnk')):
                    policy = cls.OPEN_APP_POLICY
                elif real_target.lower().endswith(('.py', '.js', '.ps1', '.sh', '.vbs')):
                    policy = cls.SCRIPT_EXECUTION_POLICY
                else:
                    policy = cls.FILE_READ_POLICY

            # Shortcut target resolution (.lnk files)
            check_target = real_target
            is_shortcut = real_target.lower().endswith('.lnk')
            if is_shortcut and os.path.exists(real_target):
                resolved = cls._resolve_shortcut_target(real_target)
                if resolved:
                    check_target = os.path.realpath(os.path.abspath(resolved))

            # Classify the target
            if os.path.isdir(check_target):
                classification = "DIRECTORY"
            elif check_target.lower().endswith(('.exe', '.com', '.msi')):
                classification = "EXECUTABLE"
            elif check_target.lower().endswith(('.py', '.js', '.bat', '.cmd', '.ps1', '.sh', '.vbs')):
                classification = "SCRIPT"
            elif is_shortcut:
                classification = "SHORTCUT"
            elif check_target.lower().endswith(('.txt', '.csv', '.json', '.md', '.docx', '.xlsx', '.pdf')):
                classification = "DOCUMENT"
            else:
                classification = "UNKNOWN"

            # Security Rule: Block PowerShell/CMD injections or dangerous shell characters
            dangerous_chars = ["&", "|", ";", "$", "`", "<", ">", "\n", "\r"]
            if any(char in target_path for char in dangerous_chars):
                cls._log_sandbox_result(
                    policy=policy,
                    resolved_path=check_target,
                    trust_zone="NONE",
                    classification=classification,
                    validation="FAILED",
                    reason="Path contains dangerous shell metacharacters."
                )
                return False

            # Security Rule: Windows/System32 protection
            system_root = os.path.realpath(os.path.abspath(os.environ.get("SystemRoot", r"C:\Windows")))
            is_in_windows_dir = False
            try:
                if os.path.commonpath([os.path.normcase(system_root), os.path.normcase(check_target)]) == os.path.normcase(system_root):
                    is_in_windows_dir = True
            except ValueError:
                pass

            filename = os.path.basename(check_target).lower()
            if is_in_windows_dir:
                if filename not in cls.SYSTEM_COMMAND_WHITELIST:
                    cls._log_sandbox_result(
                        policy=policy,
                        resolved_path=check_target,
                        trust_zone="SYSTEM_WINDOWS",
                        classification=classification,
                        validation="FAILED",
                        reason=f"Access to Windows system binary '{filename}' is restricted."
                    )
                    return False
                else:
                    # Whitelisted system command: allow it under SYSTEM_WINDOWS zone
                    cls._log_sandbox_result(
                        policy=policy,
                        resolved_path=check_target,
                        trust_zone="SYSTEM_WINDOWS",
                        classification=classification,
                        validation="PASSED"
                    )
                    return True

            # Resolve trust zones
            zones = cls._resolve_trust_zones()
            matched_zone = "NONE"

            # Find matching zone
            matching_zones = []
            for zone_name, zone_path in zones.items():
                if os.path.exists(zone_path):
                    try:
                        if os.path.commonpath([os.path.normcase(zone_path), os.path.normcase(check_target)]) == os.path.normcase(zone_path):
                            matching_zones.append((zone_name, zone_path))
                    except ValueError:
                        continue

            if matching_zones:
                matching_zones.sort(key=lambda x: len(x[1]), reverse=True)
                matched_zone = matching_zones[0][0]

            # Validate against policy allowed zones
            allowed_zones = cls.POLICY_ALLOWED_ZONES.get(policy, [])
            if matched_zone in allowed_zones:
                cls._log_sandbox_result(
                    policy=policy,
                    resolved_path=check_target,
                    trust_zone=matched_zone,
                    classification=classification,
                    validation="PASSED"
                )
                return True
            else:
                cls._log_sandbox_result(
                    policy=policy,
                    resolved_path=check_target,
                    trust_zone=matched_zone,
                    classification=classification,
                    validation="FAILED",
                    reason=f"Path not within whitelisted zones for policy {policy}."
                )
                return False

        except Exception as e:
            log.error(f"Sandbox security check failed for target: {target_path}. Error: {e}")
            return False

    # Alphanumeric limits for safe app names
    APP_NAME_REGEX = re.compile(r"^[a-zA-Z0-9_\-\s\.]{1,50}$")

    # The only system_action verbs the sandbox will ever execute. Shared by
    # compile_intent (to sanitize) and validate_action (to reject poisoned
    # payloads), so the two can never drift apart.
    _ALLOWED_SYSTEM_VERBS = frozenset({
        "mute", "unmute", "volume_up", "volume_down", "set_volume",
        "lock", "shutdown", "sleep",
    })
    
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
        "open_url": {
            "privileged": False,
            "validation_keys": ["url", "browser"],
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
            "validation_keys": ["action", "level"],
        },
        "screenshot": {
            "privileged": False,
            "validation_keys": [],
        }
    }

    # Audio controls are low-risk and immediately reversible; they execute
    # without a multi-turn confirmation prompt. All other system_action verbs
    # (lock, sleep, shutdown) and close_app require explicit user approval.
    _LOW_RISK_SYSTEM_VERBS = frozenset({
        "mute", "unmute", "volume_up", "volume_down", "set_volume",
    })

    _approval_callback: Optional[Callable[[str, Dict[str, Any]], bool]] = None
    _screenshot_handler: Optional[Callable[[], Any]] = None
    _output_sink: Optional[Any] = None
    _approval_tokens: Dict[str, Tuple[str, str, float]] = {}
    _approval_tokens_lock = __import__("threading").Lock()
    _APPROVAL_TOKEN_TTL = 120.0

    @classmethod
    def set_approval_handler(cls, callback: Optional[Callable[[str, Dict[str, Any]], bool]]) -> None:
        """Register the user interactive approval checker for privileged commands."""
        cls._approval_callback = callback

    @classmethod
    def set_screenshot_handler(cls, handler: Optional[Callable[[], Any]]) -> None:
        """Register the screenshot callable injected by the composition root."""
        cls._screenshot_handler = handler

    @classmethod
    def set_output_sink(cls, sink: Optional[Any]) -> None:
        """Register the OutputSink forwarded to delegated actions such as play_song."""
        cls._output_sink = sink

    @classmethod
    def requires_approval(cls, action_type: str, params: Dict[str, Any]) -> bool:
        """Return True when an action requires explicit user confirmation.

        Reversible audio controls under ``system_action`` are explicitly
        classified low-risk so direct commands like "mute" or "volume down"
        keep working in one turn. Destructive/session-disruptive verbs
        (``lock``, ``sleep``, ``shutdown``), ``close_app``, and any unknown
        action always fail closed and require explicit approval.
        """
        meta = cls.OS_ACTION_REGISTRY.get(action_type)
        if meta is None:
            return True
        if not meta.get("privileged", True):
            return False
        if action_type == "system_action":
            verb = str(params.get("action", "")).strip()
            if verb in cls._LOW_RISK_SYSTEM_VERBS:
                return False
        return True

    @classmethod
    def _canonical_params(cls, params: Dict[str, Any]) -> str:
        import json
        return json.dumps(params or {}, sort_keys=True, default=str)

    @classmethod
    def issue_approval_token(
        cls,
        action_type: str,
        params: Dict[str, Any],
        ttl: float = _APPROVAL_TOKEN_TTL,
    ) -> str:
        """Issue a single-use approval token bound to one exact action & params."""
        import time
        import uuid

        token = uuid.uuid4().hex
        now = time.time()
        expires_at = now + ttl
        sig = cls._canonical_params(params)
        with cls._approval_tokens_lock:
            # Prune expired entries opportunistically.
            expired = [k for k, (_a, _p, exp) in cls._approval_tokens.items() if exp <= now]
            for k in expired:
                cls._approval_tokens.pop(k, None)
            cls._approval_tokens[token] = (action_type, sig, expires_at)
        return token

    @classmethod
    def _consume_approval_token(
        cls,
        token: Optional[str],
        action_type: str,
        params: Dict[str, Any],
    ) -> bool:
        """Verify and consume a single-use approval token. Never reusable."""
        if not token:
            return False
        import time

        now = time.time()
        sig = cls._canonical_params(params)
        with cls._approval_tokens_lock:
            entry = cls._approval_tokens.pop(token, None)
        if entry is None:
            return False
        tok_action, tok_sig, expires_at = entry
        return tok_action == action_type and tok_sig == sig and expires_at > now

    @classmethod
    def compile_intent(cls, intent_data: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        """
        Intent-to-Action Compiler: Compiles dynamic LLM intent structures
        into highly sanitized whitelisted action payloads.
        """
        raw_intent = intent_data.get("intent", "none")
        raw_entities = intent_data.get("entities", {})

        # Route open_app for URL or known web apps to open_url
        if raw_intent == "open_app":
            app_val = str(raw_entities.get("app", "")).strip().lower()
            try:
                from execution.system_actions import SystemActions
                is_url_target = app_val.startswith(("http://", "https://", "mailto:")) or "." in app_val
                is_web_app = app_val in SystemActions.WEB_APPS
                if is_url_target or is_web_app:
                    raw_intent = "open_url"
                    url = app_val
                    if url in SystemActions.WEB_APPS:
                        url = SystemActions.WEB_APPS[url]
                    elif not url.startswith(("http://", "https://", "mailto:")):
                        url = "https://" + url
                    raw_entities = {
                        "url": url,
                        "browser": raw_entities.get("browser", "")
                    }
            except Exception as e:
                log.warning(f"Sandbox Compiler: Error checking web app mapping: {e}")

        if raw_intent not in cls.OS_ACTION_REGISTRY:
            log.warning(f"Sandbox Compiler: Unregistered command intent ignored: {raw_intent}")
            return "none", {}

        compiled_params = {}
        registry_meta = cls.OS_ACTION_REGISTRY[raw_intent]

        # Extract and sanitize only whitelisted parameter keys
        for key in registry_meta["validation_keys"]:
            val = str(raw_entities.get(key, "")).strip()
            # Strict parameter sanitization
            if key == "url":
                is_safe, _ = BrowserLaunchValidator.validate_url(val)
                if is_safe:
                    compiled_params[key] = val
                else:
                    compiled_params[key] = ""
            elif key == "app" or key == "browser" or key == "platform":
                if val and cls.APP_NAME_REGEX.match(val):
                    compiled_params[key] = val.lower()
                else:
                    compiled_params[key] = ""
            elif key == "song":
                # Remove quotes and dangerous metacharacters from music queries
                compiled_params[key] = re.sub(r"[^\w\s\-\']", "", val)
            elif key == "action":
                # Allowed core OS control verbs
                if val in cls._ALLOWED_SYSTEM_VERBS:
                    compiled_params[key] = val
                else:
                    # Refuse the whole intent: a system_action with no valid
                    # verb is not executable, and emitting a poisoned payload
                    # would only trigger a bogus privileged-approval prompt.
                    log.warning(f"Sandbox Compiler: Rejected system action parameter: {val}")
                    return "none", {}
            elif key == "level":
                # Volume level: integers only, clamped to 0-100.
                if val.isdigit():
                    compiled_params[key] = max(0, min(100, int(val)))

        return raw_intent, compiled_params

    @classmethod
    def validate_action(cls, action_type: str, params: Dict[str, Any]) -> bool:
        """Strict Whitelist Validator: returns True if parameters satisfy security policies."""
        if action_type not in cls.OS_ACTION_REGISTRY:
            return False

        # A system_action whose verb was rejected at compile time is stored as
        # "none". That is not a real action: refuse it here so a privileged
        # approval can never be requested for a no-op (this is what produced the
        # "[SECURITY WARNING] ... {'action': 'none'}" spam).
        if action_type == "system_action":
            action = params.get("action", "")
            if action not in cls._ALLOWED_SYSTEM_VERBS:
                log.error(f"Sandbox Security Violation: invalid system_action verb '{action}'.")
                return False

        # Validate app names
        app = params.get("app")
        if app and not cls.APP_NAME_REGEX.match(app):
            log.error(f"Sandbox Security Violation: App name '{app}' violates safety constraints.")
            return False

        # Validate URLs
        url = params.get("url")
        if url:
            is_safe, reason = BrowserLaunchValidator.validate_url(url)
            if not is_safe:
                log.error(f"Sandbox Security Violation: URL '{url}' is unsafe: {reason}")
                return False

        # Validate dynamic command injections. The URL key is exempt from the
        # `&` check only: query strings legitimately contain `&`, and the URL
        # has already passed BrowserLaunchValidator above (which still rejects
        # shell metacharacters other than `&`). All other metacharacters remain
        # forbidden everywhere, including URLs.
        _dangerous = ["&", "|", ";", "$", "`", "<", ">", "\n", "\r"]
        for k, v in params.items():
            chars = [c for c in _dangerous if not (k == "url" and c == "&")]
            if isinstance(v, str) and any(char in v for char in chars):
                log.error(f"Sandbox Security Violation: Dangerous shell parameter character found in key '{k}': '{v}'")
                return False

        return True

    @classmethod
    def execute_action(
        cls,
        action_type: str,
        params: Dict[str, Any],
        *,
        approval_token: Optional[str] = None,
    ) -> bool:
        """
        Safe Subprocess Executor: Executes compiled, validated action payloads
        strictly using lists and shell-less execution parameters.
        """
        # 1. Verification and compilation
        if not cls.validate_action(action_type, params):
            raise SecurityPolicyError(f"Action '{action_type}' failed pre-execution safety checks.")

        # 2. Permission Approval check (tiered: low-risk audio verbs allowed;
        #    lock/sleep/shutdown, close_app, and any future privileged action
        #    require either a single-use approval token bound to the exact
        #    action+params or an explicit approval handler returning True).
        if cls.requires_approval(action_type, params):
            token_ok = cls._consume_approval_token(approval_token, action_type, params)
            if not token_ok:
                if cls._approval_callback is not None:
                    approved = bool(cls._approval_callback(action_type, params))
                    if not approved:
                        log.info(f"Sandbox Permission System: Privileged action '{action_type}' rejected.")
                        return False
                else:
                    log.warning(
                        f"Sandbox Permission System: Privileged action '{action_type}' "
                        "blocked because no approval handler or valid token was provided."
                    )
                    return False

        # 3. Secure Execution Registry Dispatcher
        try:
            if action_type == "open_url":
                url = params.get("url", "")
                browser = params.get("browser", "")
                if not url:
                    return False
                
                is_safe, reason = BrowserLaunchValidator.validate_url(url)
                if not is_safe:
                    cls._log_sandbox_result(
                        policy=cls.URL_EXECUTION_POLICY,
                        resolved_path=url,
                        trust_zone="NONE",
                        classification="URL",
                        validation="FAILED",
                        reason=reason
                    )
                    return False

                log.info(f"Sandbox: Executing safe open URL dispatcher for: {url}")
                try:
                    from execution.system_actions import SystemActions
                    SystemActions.open_url(url, browser if browser else None)
                    cls._log_sandbox_result(
                        policy=cls.URL_EXECUTION_POLICY,
                        resolved_path=url,
                        trust_zone="SYSTEM_URI",
                        classification="URL",
                        validation="PASSED"
                    )
                    print(f"[Sandbox]\nPolicy: {cls.URL_EXECUTION_POLICY}\nResolved URL: {url}\nValidation: PASSED\nBrowser Launch: SUCCESS")
                    return True
                except Exception as e:
                    cls._log_sandbox_result(
                        policy=cls.URL_EXECUTION_POLICY,
                        resolved_path=url,
                        trust_zone="SYSTEM_URI",
                        classification="URL",
                        validation="FAILED",
                        reason=f"Browser launch failed: {e}"
                    )
                    print(f"[Sandbox]\nPolicy: {cls.URL_EXECUTION_POLICY}\nResolved URL: {url}\nValidation: PASSED\nBrowser Launch: FAILED")
                    return False

            elif action_type == "open_app":
                app_name = params.get("app", "")
                if not app_name:
                    return False

                # Enforce context-aware path sandboxing before launching local executables!
                if not cls.is_safe_path(app_name, policy=cls.OPEN_APP_POLICY):
                    raise SecurityPolicyError(f"Application path or name '{app_name}' violates sandbox constraints.")

                # Delegate to the proven unified opener instead of a raw
                # `cmd /c start <name>`. A bare friendly name like "chrome" is
                # not a launchable command — the old path failed for every
                # app that isn't literally on PATH. SystemActions.open_app
                # resolves friendly names → real executables (cache, priority
                # paths, PATH scan, WINDOWS_APPS) and enforces the same
                # OPEN_APP_POLICY before launching, so behaviour stays sandboxed.
                log.info(f"Sandbox: Executing safe open app dispatcher for: {app_name}")
                try:
                    from execution.system_actions import SystemActions
                    result = SystemActions.open_app(app_name, want_app=True)
                    if isinstance(result, tuple):
                        return bool(result[0])
                    return True
                except Exception as exc:
                    log.error(f"Sandbox: open_app delegation failed: {exc}")
                    return False

            elif action_type == "close_app":
                app_name = params.get("app", "")
                if not app_name:
                    return False

                # Delegate to the intent-aware closer instead of a raw
                # `taskkill <name>.exe`. The old path killed nothing for
                # friendly names ("file explorer" is explorer.exe) and knew
                # nothing about tabs, browsers or protected processes.
                log.info(f"Sandbox: Delegating close_app for target: {app_name}")
                try:
                    from execution.system_actions import SystemActions
                    ok, _msg = SystemActions.close_app(app_name)
                    return bool(ok)
                except Exception as exc:
                    log.error(f"Sandbox: close_app delegation failed: {exc}")
                    return False

            elif action_type == "play_song":
                song = params.get("song", "")
                browser = params.get("browser", "chrome")
                # The "platform" parameter is honoured here: spotify requests
                # resolve against Spotify, everything else against YouTube.
                # Delegation to MediaSearcher keeps this path consistent with
                # the deterministic "play ..." command path (action_executor),
                # which already handles both platforms via the same routine.
                platform = params.get("platform", "") or "youtube"
                if not song:
                    return False

                log.info(
                    f"Sandbox: Playing '{song}' on {platform} via browser '{browser}'"
                )
                try:
                    from execution.media_search import MediaSearcher
                    if cls._output_sink is not None:
                        MediaSearcher.play_song(
                            song,
                            platform=platform,
                            browser_exec=browser,
                            output=cls._output_sink,
                        )
                    else:
                        MediaSearcher.play_song(
                            song,
                            platform=platform,
                            browser_exec=browser,
                        )
                    return True
                except Exception as exc:
                    log.error(f"Sandbox: play_song delegation failed: {exc}")
                    return False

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
                elif action == "set_volume":
                    from execution.system_actions import SystemActions
                    return bool(SystemActions.set_volume(int(params.get("level", 50))))
                elif action in ("mute", "unmute", "volume_up", "volume_down"):
                    # Audio verbs are validated but were never dispatched, so
                    # the sandbox silently failed them. Route to the same
                    # SystemActions helpers the manual path uses.
                    from execution.system_actions import SystemActions
                    if action == "mute":
                        return bool(SystemActions.mute_volume())
                    if action == "unmute":
                        return bool(SystemActions.unmute_volume())
                    if action == "volume_up":
                        ok, _level, _msg = SystemActions.increase_volume(10)
                        return bool(ok)
                    ok, _level, _msg = SystemActions.decrease_volume(10)
                    return bool(ok)
                return False

            elif action_type == "screenshot":
                # Routed via injected screenshot handler (no jarvis.py import)
                log.info("Sandbox: Triggering screenshot action...")
                if cls._screenshot_handler is None:
                    log.warning("Sandbox: screenshot handler not configured.")
                    return False
                cls._screenshot_handler()
                return True

        except Exception as e:
            log.error(f"Sandbox: Runtime execution failure: {e}")
            return False

        return False
