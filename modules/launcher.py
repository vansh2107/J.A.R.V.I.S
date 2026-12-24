"""
modules/launcher.py — Intelligent Intent-Based Launcher for JARVIS

Architecture:
  IntentClassifier   → classifies command into APP / FILE / WEB / FOLLOWUP / UNKNOWN
  ContextMemory      → tracks last opened entity for follow-up resolution
  AppLauncher        → opens installed apps (LocalAppCache → WINDOWS_APPS → legacy)
  FileResolver       → opens files/folders (FileOpener, known folders)
  BrowserLauncher    → opens URLs / web apps in the right browser
  LauncherOrchestrator → single entry point, routes through all of the above

All state changes go through LauncherOrchestrator.launch().
"""

from __future__ import annotations

import difflib
import logging
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional, Tuple

# ── Intent types ──────────────────────────────────────────────────────────────

class Intent(Enum):
    APP     = auto()   # "open spotify app", "launch vscode"
    FILE    = auto()   # "open notes", "open my project"
    WEB     = auto()   # "open youtube in browser", "open lovable.dev"
    FOLLOWUP= auto()   # "open it", "open that again"
    UNKNOWN = auto()


# ── Confidence thresholds ─────────────────────────────────────────────────────

_CONF_HIGH   = 0.85   # execute directly
_CONF_MEDIUM = 0.60   # execute with note
_CONF_LOW    = 0.40   # ask for clarification


# ── Last-opened entity (persistent within session) ───────────────────────────

@dataclass
class OpenedEntity:
    intent:    Intent
    name:      str          # human-readable name
    path:      str = ""     # local path (if file/app)
    url:       str = ""     # URL (if web)
    browser:   str = ""     # browser used
    timestamp: float = field(default_factory=time.time)


class ContextMemory:
    """Tracks the last opened entity for follow-up resolution."""

    def __init__(self):
        self._last: Optional[OpenedEntity] = None
        self._lock = threading.Lock()

    def record(self, entity: OpenedEntity) -> None:
        with self._lock:
            self._last = entity

    def get_last(self) -> Optional[OpenedEntity]:
        with self._lock:
            return self._last

    def resolve_followup(self, command: str) -> Optional[OpenedEntity]:
        """Return last entity if command is a follow-up reference."""
        cmd = command.lower().strip()
        FOLLOWUP_PHRASES = (
            "open it", "open that", "open it again", "open that again",
            "launch it", "launch that", "start it", "reopen it",
            "continue", "resume it", "go back to it",
        )
        if any(cmd == p or cmd.startswith(p) for p in FOLLOWUP_PHRASES):
            return self.get_last()
        return None


# Module-level singleton
context_memory = ContextMemory()


# ── Intent Classifier ─────────────────────────────────────────────────────────

class IntentClassifier:
    """
    Classifies a parsed open command into an Intent with a confidence score.

    Signal priority (highest → lowest):
      1. Explicit "app" / "application" keyword → APP
      2. Explicit browser / web keyword → WEB
      3. URL-like target → WEB
      4. Known web-app name → WEB
      5. Known installed app name → APP
      6. Known file extension or path → FILE
      7. Generic "open X" with no signals → FILE (local-first policy)
    """

    # Keywords that strongly signal APP intent
    APP_KEYWORDS = {" app", " application", " program", " software", " exe"}

    # Keywords that strongly signal WEB intent
    WEB_KEYWORDS = {
        "in browser", "on browser", "in chrome", "on chrome",
        "in brave", "on brave", "in edge", "on edge",
        "in firefox", "on firefox", "website", "web app",
        "online", "on the web", "on web",
    }

    # Follow-up phrases
    FOLLOWUP_PHRASES = (
        "open it", "open that", "open it again", "open that again",
        "launch it", "launch that", "start it", "reopen it",
        "continue", "resume it", "go back to it",
    )

    @classmethod
    def classify(
        cls,
        raw_command: str,
        target: str,
        force_browser: bool,
        skip_files: bool,
    ) -> Tuple[Intent, float]:
        """
        Returns (Intent, confidence).
        raw_command: full original command (for keyword scanning)
        target: cleaned target string after verb/browser stripping
        """
        cmd_lower = raw_command.lower()
        tgt_lower = target.lower().strip()

        # ── Follow-up ─────────────────────────────────────────────────────────
        if any(cmd_lower.strip() == p or cmd_lower.strip().startswith(p)
               for p in cls.FOLLOWUP_PHRASES):
            return Intent.FOLLOWUP, 0.99

        # ── Explicit APP keyword ──────────────────────────────────────────────
        if any(kw in cmd_lower for kw in cls.APP_KEYWORDS):
            return Intent.APP, 0.97

        # ── Explicit WEB keyword ──────────────────────────────────────────────
        if force_browser or any(kw in cmd_lower for kw in cls.WEB_KEYWORDS):
            return Intent.WEB, 0.97

        # ── URL-like target ───────────────────────────────────────────────────
        if _is_url(tgt_lower):
            return Intent.WEB, 0.99

        # ── Known web-app name ────────────────────────────────────────────────
        from modules.launcher import _WEB_APP_NAMES
        if tgt_lower in _WEB_APP_NAMES:
            return Intent.WEB, 0.95

        # ── Known installed app (LocalAppCache hit) ───────────────────────────
        try:
            from memory.app_cache import LocalAppCache
            if LocalAppCache.find(tgt_lower):
                return Intent.APP, 0.90
        except Exception:
            pass

        # ── Known Windows app ─────────────────────────────────────────────────
        try:
            from execution.system_actions import SystemActions
            if tgt_lower in SystemActions.WINDOWS_APPS:
                return Intent.APP, 0.92
        except Exception:
            pass

        # ── File extension hint ───────────────────────────────────────────────
        FILE_EXTS = (".py", ".js", ".ts", ".txt", ".pdf", ".docx", ".xlsx",
                     ".pptx", ".csv", ".json", ".md", ".html", ".css",
                     ".png", ".jpg", ".mp4", ".mp3", ".zip")
        if any(tgt_lower.endswith(ext) for ext in FILE_EXTS):
            return Intent.FILE, 0.95

        # ── skip_files flag means user said "app" or specified browser ────────
        if skip_files:
            return Intent.APP, 0.80

        # ── Default: local-first (FILE) for generic "open X" ─────────────────
        return Intent.FILE, 0.65


# ── URL helpers ───────────────────────────────────────────────────────────────

def _is_url(text: str) -> bool:
    """Returns True if text looks like a URL or domain name."""
    text = text.strip().lower()
    if text.startswith(("http://", "https://", "www.")):
        return True
    if "." not in text:
        return False
    NON_URL_EXTS = (".exe", ".txt", ".pdf", ".docx", ".xlsx", ".zip",
                    ".png", ".jpg", ".jpeg", ".gif", ".mp3", ".mp4",
                    ".py", ".js", ".html", ".css", ".json", ".log")
    if text.endswith(NON_URL_EXTS):
        return False
    domain_part = text.split("/")[0]
    if " " in domain_part:
        return False
    tld = domain_part.rsplit(".", 1)[-1]
    return len(tld) >= 2 and tld.isalpha()


def _normalize_url(url: str) -> str:
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


# ── Web-app name set (for fast lookup) ───────────────────────────────────────
# Populated lazily from SystemActions.WEB_APPS
_WEB_APP_NAMES: set = set()

def _ensure_web_app_names() -> None:
    global _WEB_APP_NAMES
    if _WEB_APP_NAMES:
        return
    try:
        from execution.system_actions import SystemActions
        _WEB_APP_NAMES = set(SystemActions.WEB_APPS.keys())
    except Exception:
        pass


# ── App Launcher ──────────────────────────────────────────────────────────────

class AppLauncher:
    """
    Launches installed applications.
    Priority:
      1. LocalAppCache (Start Menu + Program Files scan)
      2. WINDOWS_APPS (UWP / URI schemes / built-in exe)
      3. Legacy _find_local_path (PATH + targeted exe scan)
      4. Browser fallback (official website)
    """

    @staticmethod
    def launch(target: str, browser_name: Optional[str] = None) -> Tuple[bool, str]:
        """
        Returns (success, message).
        """
        tgt = target.strip()
        tgt_lower = tgt.lower()

        try:
            from memory.app_cache import LocalAppCache
            from execution.system_actions import SystemActions
            from utilities.colors import Colors
        except Exception as e:
            return False, f"Import error: {e}"

        # 1. LocalAppCache
        local_path = LocalAppCache.find(tgt_lower)
        if local_path:
            logging.debug(f"AppLauncher: LocalAppCache hit {tgt_lower!r} → {local_path}")
            try:
                os.startfile(local_path)
                return True, f"Opened {tgt} locally"
            except Exception as e:
                logging.warning(f"AppLauncher: LocalAppCache launch failed: {e}")

        # 2. WINDOWS_APPS
        if tgt_lower in SystemActions.WINDOWS_APPS:
            win_cmd = SystemActions.WINDOWS_APPS[tgt_lower]
            logging.debug(f"AppLauncher: WINDOWS_APPS hit {tgt_lower!r} → {win_cmd}")
            try:
                os.startfile(win_cmd)
                return True, f"Opened {tgt} via Windows shortcut"
            except Exception as e:
                logging.warning(f"AppLauncher: WINDOWS_APPS launch failed: {e}")

        # 3. Legacy path scan
        aliases = {
            "vs code": "Code.exe", "vscode": "Code.exe",
            "spotify": "Spotify.exe", "brave": "brave.exe",
            "chrome": "chrome.exe", "edge": "msedge.exe",
        }
        exec_name = aliases.get(tgt_lower,
                                tgt_lower if tgt_lower.endswith(".exe")
                                else f"{tgt_lower}.exe")
        legacy_path = SystemActions._find_local_path(exec_name)
        if legacy_path:
            logging.debug(f"AppLauncher: legacy path hit {tgt_lower!r} → {legacy_path}")
            try:
                os.startfile(legacy_path)
                return True, f"Opened {tgt} via legacy path"
            except Exception as e:
                logging.warning(f"AppLauncher: legacy launch failed: {e}")

        # 4. Browser fallback — open official website
        _ensure_web_app_names()
        if tgt_lower in _WEB_APP_NAMES:
            url = SystemActions.WEB_APPS[tgt_lower]
            BrowserLauncher.open_url(url, browser_name)
            return True, f"Opened {tgt} in browser (no local install found)"

        # 5. Domain guess
        guessed = f"https://{tgt_lower.replace(' ', '')}.com"
        try:
            import requests as _req
            r = _req.head(guessed, timeout=2, allow_redirects=True)
            if r.status_code < 400:
                BrowserLauncher.open_url(guessed, browser_name)
                return True, f"Opened {guessed} (domain guess)"
        except Exception:
            pass

        return False, f"Could not find application: {tgt}"


# ── File Resolver ─────────────────────────────────────────────────────────────

class FileResolver:
    """
    Resolves and opens local files and folders.
    Only searches local filesystem — never opens browser.
    """

    @staticmethod
    def resolve(target: str) -> Tuple[bool, str, str]:
        """
        Returns (found, path, message).
        """
        tgt_lower = target.lower().strip()

        try:
            from execution.file_opener import FileOpener
        except Exception as e:
            return False, "", f"Import error: {e}"

        # Guard: never resolve URL-like targets
        if _is_url(tgt_lower):
            return False, "", "Target looks like a URL, not a file"

        result = FileOpener.find(tgt_lower)
        if result:
            path, count = result
            if os.path.exists(path):
                return True, path, f"Found {'folder' if os.path.isdir(path) else 'file'}: {os.path.basename(path)}"

        return False, "", f"No local file or folder found for: {target}"

    @staticmethod
    def open(path: str) -> Tuple[bool, str]:
        """Open a resolved path."""
        try:
            from core.sandbox import SecureExecutionSandbox
            if not SecureExecutionSandbox.is_safe_path(path):
                return False, "Access denied: Target path violates directory traversal boundaries."
            os.startfile(path)
            return True, f"Opened {os.path.basename(path)}"
        except Exception as e:
            return False, str(e)


# ── Browser Launcher ──────────────────────────────────────────────────────────

class BrowserLauncher:
    """Opens URLs in the specified browser."""

    BROWSER_EXES = {
        "chrome": "chrome.exe",
        "brave":  "brave.exe",
        "edge":   "msedge.exe",
        "firefox":"firefox.exe",
    }

    @classmethod
    def open_url(cls, url: str, browser_name: Optional[str] = None) -> None:
        """Open URL in the specified browser, falling back to system default."""
        try:
            from execution.system_actions import SystemActions
            SystemActions.open_url(url, browser_name)
        except Exception:
            from core.sandbox import SecureExecutionSandbox
            if SecureExecutionSandbox.is_safe_path(url, SecureExecutionSandbox.URL_EXECUTION_POLICY):
                import webbrowser
                webbrowser.open(url, new=2)

    @classmethod
    def open_web_app(cls, name: str, browser_name: Optional[str] = None) -> Tuple[bool, str]:
        """Open a known web app by name."""
        _ensure_web_app_names()
        try:
            from execution.system_actions import SystemActions
            if name in SystemActions.WEB_APPS:
                url = SystemActions.WEB_APPS[name]
                cls.open_url(url, browser_name)
                return True, f"Opened {name} at {url}"
        except Exception as e:
            return False, str(e)
        return False, f"Unknown web app: {name}"


# ── Launcher Orchestrator ─────────────────────────────────────────────────────

class LauncherOrchestrator:
    """
    Single entry point for all open/launch/start commands.

    Usage:
        result = LauncherOrchestrator.launch(
            raw_command="open spotify app",
            target="spotify",
            force_browser=False,
            browser_name=None,
            skip_files=True,
            memory=memory,
        )
    """

    @staticmethod
    def launch(
        raw_command: str,
        target: str,
        force_browser: bool = False,
        browser_name: Optional[str] = None,
        skip_files: bool = False,
        want_app: bool = False,
        memory=None,
    ) -> dict:
        """
        Returns a result dict:
        {
            "success":  bool,
            "intent":   Intent,
            "confidence": float,
            "message":  str,
            "feedback": str,   # human-readable JARVIS response
        }

        Delegates all routing logic to SystemActions.open_app which is the
        single authoritative implementation. This wrapper exists so callers
        in jarvis.py can use a consistent result-dict interface.
        """
        _ensure_web_app_names()

        tgt = target.strip()

        # ── Follow-up resolution (session-level context_memory) ───────────────
        last = context_memory.resolve_followup(raw_command)
        if last:
            return LauncherOrchestrator._reopen(last)

        # ── Delegate to SystemActions.open_app ────────────────────────────────
        # open_app handles all routing: follow-up, URL, web-app, force_browser,
        # want_app, file-extension, generic file-first, app fallback.
        # It calls jarvis_say() internally, so we just need to return a result dict.
        try:
            from execution.system_actions import SystemActions
        except Exception as e:
            return {
                "success": False, "intent": Intent.UNKNOWN, "confidence": 0.0,
                "message": str(e), "feedback": "Import error in LauncherOrchestrator.",
            }

        try:
            result = SystemActions.open_app(
                target=tgt,
                force_browser=force_browser,
                browser_name=browser_name,
                skip_files=skip_files,
                want_app=want_app,
                announce=False,
            )
            if isinstance(result, tuple) and len(result) == 2:
                ok, msg = bool(result[0]), str(result[1])
            else:
                ok, msg = True, f"Opened {tgt}, Boss."
            if not ok:
                return {
                    "success": False,
                    "intent": Intent.APP if (want_app or skip_files) else Intent.FILE,
                    "confidence": 0.0,
                    "message": msg,
                    "feedback": msg,
                }
            # Record in session context_memory for follow-up ("open it again")
            entity = OpenedEntity(
                intent=Intent.APP if (want_app or skip_files) else Intent.FILE,
                name=tgt.lower(),
                browser=browser_name or "",
            )
            context_memory.record(entity)
            if memory:
                memory.last_app = tgt.lower()
                memory.save_memory()
            return {
                "success": True,
                "intent": Intent.APP if (want_app or skip_files) else Intent.FILE,
                "confidence": 0.95,
                "message": msg,
                "feedback": msg,
            }
        except Exception as e:
            logging.error(f"LauncherOrchestrator: open_app raised: {e}")
            return {
                "success": False, "intent": Intent.UNKNOWN, "confidence": 0.0,
                "message": str(e),
                "feedback": f"Something went wrong opening '{tgt}', Boss.",
            }

    # ── Internal route handlers ───────────────────────────────────────────────

    @staticmethod
    def _launch_web(tgt: str, tgt_lower: str, browser_name: Optional[str], confidence: float) -> dict:
        try:
            from execution.system_actions import SystemActions
        except Exception as e:
            return {"success": False, "intent": Intent.WEB, "confidence": confidence,
                    "message": str(e), "feedback": "Import error."}

        # Known web app
        if tgt_lower in SystemActions.WEB_APPS:
            url = SystemActions.WEB_APPS[tgt_lower]
            BrowserLauncher.open_url(url, browser_name)
            entity = OpenedEntity(Intent.WEB, tgt_lower, url=url, browser=browser_name or "")
            context_memory.record(entity)
            return {
                "success": True, "intent": Intent.WEB, "confidence": confidence,
                "message": f"Opened {tgt_lower} at {url}",
                "feedback": f"Opening {tgt.capitalize()}, Boss.",
            }

        # Direct URL
        if _is_url(tgt_lower):
            url = _normalize_url(tgt)
            BrowserLauncher.open_url(url, browser_name)
            entity = OpenedEntity(Intent.WEB, tgt_lower, url=url, browser=browser_name or "")
            context_memory.record(entity)
            return {
                "success": True, "intent": Intent.WEB, "confidence": confidence,
                "message": f"Opened URL: {url}",
                "feedback": f"Opening {tgt_lower}, Boss.",
            }

        # Domain guess
        guessed = f"https://{tgt_lower.replace(' ', '')}.com"
        try:
            import requests as _req
            r = _req.head(guessed, timeout=2, allow_redirects=True)
            if r.status_code < 400:
                BrowserLauncher.open_url(guessed, browser_name)
                entity = OpenedEntity(Intent.WEB, tgt_lower, url=guessed, browser=browser_name or "")
                context_memory.record(entity)
                return {
                    "success": True, "intent": Intent.WEB, "confidence": 0.75,
                    "message": f"Opened {guessed}",
                    "feedback": f"Opening {tgt_lower}.com, Boss.",
                }
        except Exception:
            pass

        # Google search fallback
        search_url = f"https://www.google.com/search?q={tgt_lower.replace(' ', '+')}"
        BrowserLauncher.open_url(search_url, browser_name)
        return {
            "success": True, "intent": Intent.WEB, "confidence": 0.5,
            "message": f"Searched Google for: {tgt}",
            "feedback": f"No direct match found. Searching online for '{tgt}', Boss.",
        }

    @staticmethod
    def _launch_app(tgt: str, tgt_lower: str, browser_name: Optional[str],
                    confidence: float, memory) -> dict:
        # Check WEB_APPS first — some "apps" are web-only (ChatGPT, Instagram, etc.)
        try:
            from execution.system_actions import SystemActions
            if tgt_lower in SystemActions.WEB_APPS:
                url = SystemActions.WEB_APPS[tgt_lower]
                BrowserLauncher.open_url(url, browser_name)
                entity = OpenedEntity(Intent.WEB, tgt_lower, url=url, browser=browser_name or "")
                context_memory.record(entity)
                if memory:
                    memory.last_app = tgt_lower
                    memory.save_memory()
                return {
                    "success": True, "intent": Intent.APP, "confidence": confidence,
                    "message": f"Opened {tgt_lower} in browser (web-only app)",
                    "feedback": f"Opening {tgt.capitalize()}, Boss.",
                }
        except Exception:
            pass

        ok, msg = AppLauncher.launch(tgt, browser_name)
        if ok:
            entity = OpenedEntity(Intent.APP, tgt_lower)
            context_memory.record(entity)
            if memory:
                memory.last_app = tgt_lower
                memory.save_memory()
            return {
                "success": True, "intent": Intent.APP, "confidence": confidence,
                "message": msg,
                "feedback": f"Opening {tgt.capitalize()}, Boss.",
            }

        return {
            "success": False, "intent": Intent.APP, "confidence": confidence,
            "message": msg,
            "feedback": f"Couldn't find '{tgt}' installed, Boss. Try specifying the full name.",
        }

    @staticmethod
    def _launch_file(tgt: str, tgt_lower: str, confidence: float, memory) -> dict:
        found, path, msg = FileResolver.resolve(tgt)
        if found:
            ok, open_msg = FileResolver.open(path)
            if ok:
                entity = OpenedEntity(Intent.FILE, tgt_lower, path=path)
                context_memory.record(entity)
                if memory:
                    memory.last_app = tgt_lower
                    memory.save_memory()
                is_dir = os.path.isdir(path)
                name = os.path.basename(path)
                feedback = (f"Opening folder '{name}', Boss."
                            if is_dir else f"Opening '{name}', Boss.")
                return {
                    "success": True, "intent": Intent.FILE, "confidence": confidence,
                    "message": open_msg, "feedback": feedback,
                }
            return {
                "success": False, "intent": Intent.FILE, "confidence": confidence,
                "message": open_msg,
                "feedback": f"Found '{tgt}' but couldn't open it, Boss.",
            }

        # File not found — don't fall back to browser for generic "open X"
        # Instead, try app as a last resort
        ok, app_msg = AppLauncher.launch(tgt, None)
        if ok:
            entity = OpenedEntity(Intent.APP, tgt_lower)
            context_memory.record(entity)
            if memory:
                memory.last_app = tgt_lower
                memory.save_memory()
            return {
                "success": True, "intent": Intent.APP, "confidence": 0.70,
                "message": app_msg,
                "feedback": f"Opening {tgt.capitalize()}, Boss.",
            }

        return {
            "success": False, "intent": Intent.FILE, "confidence": confidence,
            "message": f"Nothing found for: {tgt}",
            "feedback": f"I couldn't find '{tgt}' locally, Boss. Did you mean an app or website?",
        }

    @staticmethod
    def _reopen(entity: OpenedEntity) -> dict:
        """Re-open the last opened entity."""
        if entity.intent == Intent.WEB and entity.url:
            BrowserLauncher.open_url(entity.url, entity.browser or None)
            context_memory.record(entity)
            return {
                "success": True, "intent": Intent.FOLLOWUP, "confidence": 0.99,
                "message": f"Reopened {entity.name}",
                "feedback": f"Reopening {entity.name.capitalize()}, Boss.",
            }
        if entity.intent == Intent.APP and entity.name:
            ok, msg = AppLauncher.launch(entity.name, None)
            return {
                "success": ok, "intent": Intent.FOLLOWUP, "confidence": 0.99,
                "message": msg,
                "feedback": f"Reopening {entity.name.capitalize()}, Boss." if ok
                            else f"Couldn't reopen {entity.name}, Boss.",
            }
        if entity.intent == Intent.FILE and entity.path:
            ok, msg = FileResolver.open(entity.path)
            return {
                "success": ok, "intent": Intent.FOLLOWUP, "confidence": 0.99,
                "message": msg,
                "feedback": f"Reopening {entity.name}, Boss." if ok
                            else f"Couldn't reopen {entity.name}, Boss.",
            }
        return {
            "success": False, "intent": Intent.FOLLOWUP, "confidence": 0.5,
            "message": "No previous entity to reopen",
            "feedback": "I don't have anything to reopen, Boss.",
        }
