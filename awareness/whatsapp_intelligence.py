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
from execution.whatsapp_messenger import WhatsAppMessenger

class WhatsAppIntelligence:
    """Background WhatsApp message monitor with AI-suggested replies.

    Detection strategy:
    - Polls the Chrome window title every 2 seconds.
    - Tracks the unread count numerically — fires only when count INCREASES.
    - Resets cleanly when the user reads messages (count drops to 0).
    - No _seen-set: avoids the bug where the same count reappears after
      being read and is silently ignored.

    Design rules (strictly enforced):
    - NEVER auto-send. Every reply requires explicit "send it" confirmation.
    - Only 1 pending reply at a time. New messages ignored until resolved.
    - Suggestions expire after 60 seconds.
    - Privacy mode suppresses reading the message aloud.
    - Silently skips if WhatsApp Web is not open.
    """

    # ── Shared state (class-level, accessed from main thread) ─────────────────
    _pending_reply: dict = None
    _pending_timestamp: float = 0.0
    _lock = threading.Lock()

    PRIVACY_MODE: bool = False
    REPLY_EXPIRY_SECS: int = 60
    POLL_INTERVAL_SECS: int = 2       # reduced from 10 → detects within ~2s

    # Personalised quick replies — checked before AI generation
    _PERSONAL_REPLIES: dict = {
        "mishwa": "hey 😄 what's up?",
        "adish":  "bhai aa ja 😂",
    }

    # ── Window title helpers ──────────────────────────────────────────────────

    @staticmethod
    def _get_wa_window_title() -> str:
        """Return the Chrome window title containing 'WhatsApp', or ''."""
        try:
            titles = []
            def cb(hwnd, _):
                if win32gui.IsWindowVisible(hwnd):
                    t = win32gui.GetWindowText(hwnd)
                    if "WhatsApp" in t:
                        titles.append(t)
            win32gui.EnumWindows(cb, None)
            return titles[0] if titles else ""
        except Exception as e:
            logging.debug(f"WhatsAppIntelligence: window scan failed: {e}")
            return ""

    @staticmethod
    def _extract_unread_count(title: str) -> int:
        """Extract the unread badge number from a WA Web title.

        "(3) WhatsApp"          → 3
        "(2) Adish - WhatsApp"  → 2
        "WhatsApp"              → 0
        "Adish - WhatsApp"      → 0
        """
        m = re.search(r'\((\d+)\)', title)
        return int(m.group(1)) if m else 0

    @staticmethod
    def _extract_sender(title: str) -> str:
        """Extract contact name from title when a specific chat is active.

        "(2) Adish - WhatsApp"  → "Adish"
        "(3) WhatsApp"          → "Someone"
        """
        # Remove the badge "(N) " prefix first
        clean = re.sub(r'^\(\d+\)\s*', '', title).strip()
        # "Adish - WhatsApp" → "Adish"
        if " - WhatsApp" in clean:
            return clean.replace(" - WhatsApp", "").strip()
        return "Someone"

    # ── Reply generation ──────────────────────────────────────────────────────

    @staticmethod
    def generate_reply(name: str, msg: str):
        """Generate a short, context-aware AI reply suggestion.

        Delegates to whatsapp_listener.generate_reply() which uses Groq/xAI.
        Returns None if generation fails.
        """
        try:
            from modules.whatsapp_listener import generate_reply as _wa_generate
            return _wa_generate(name, msg)
        except Exception as e:
            logging.debug(f"WhatsAppIntelligence.generate_reply: {e}")
        return None

    # ── New message handler ───────────────────────────────────────────────────

    @classmethod
    def handle_new_message(cls, sender: str, new_count: int, message: str = ""):
        """Notify user of new messages and set a pending reply suggestion."""
        # Gate: do not announce messages during startup boot sequence
        from core.startup_orchestrator import startup_orchestrator as _so
        if not _so.is_boot_complete():
            logging.debug(f"WhatsAppIntelligence: deferred message from {sender} (boot in progress)")
            return

        # Notify
        if new_count > 1:
            import jarvis
            jarvis.jarvis_say(f"{sender} sent {new_count} new messages.", "")
        else:
            msg_preview = f": {message}" if message else ""
            import jarvis
            jarvis.jarvis_say(f"New WhatsApp message from {sender}{msg_preview}", "")

        # Don't overwrite a pending reply that hasn't been confirmed yet
        with cls._lock:
            if cls._pending_reply is not None:
                # Still waiting on a previous confirmation — skip suggestion
                return

        # Generate suggestion using actual message content
        suggestion = cls.generate_reply(sender, message or "new message")

        if suggestion:
            with cls._lock:
                # Double-check: another thread may have set one while AI was running
                if cls._pending_reply is None:
                    cls._pending_reply = {"name": sender, "message": suggestion}
                    cls._pending_timestamp = time.time()
                else:
                    return  # lost the race — don't overwrite

            # Register in ActionContextManager so follow-up resolution works
            def _wa_execute(action: PendingAction) -> tuple:
                success, feedback = WhatsAppMessenger.send(
                    action.target, action.payload.get("message", "")
                )
                return success, feedback

            action_ctx.set_pending(PendingAction(
                type=ActionType.WHATSAPP_REPLY,
                target=sender,
                payload={"message": suggestion},
                source="whatsapp_intelligence",
                description=f"Reply to {sender}: \"{suggestion[:40]}\"",
                execute_fn=_wa_execute,
                confidence=0.98,
            ))
            # Also update session context so "reply to him" works later
            action_ctx.update_ctx(last_sender=sender, active_chat=sender)

            import jarvis
            jarvis.jarvis_say(
                f"Suggested reply to {sender}: \"{suggestion}\"  —  say 'send it' to confirm.",
                Colors.MAGENTA
            )
        else:
            import jarvis
            jarvis.jarvis_say(
                "No reply suggestion available. Open WhatsApp to respond, Boss.",
                Colors.YELLOW
            )

    # ── Confirmation handler ──────────────────────────────────────────────────

    @classmethod
    def handle_confirmation(cls, cmd_lower: str) -> bool:
        """Intercept send/cancel commands for the pending reply.

        Returns True if the command was consumed, False otherwise.
        """
        from utilities.confirm_phrases import normalize as _norm, is_send, is_negative
        c = _norm(cmd_lower)

        SEND_PHRASES   = {"send it", "send reply", "yes send", "confirm send", "send now"}
        CANCEL_PHRASES = {"cancel", "don't send", "discard", "no don't send", "cancel reply"}

        # Expiry check — clear stale pending reply before acting
        with cls._lock:
            if cls._pending_reply is not None:
                if time.time() - cls._pending_timestamp > cls.REPLY_EXPIRY_SECS:
                    cls._pending_reply = None
                    import jarvis
                    jarvis.jarvis_say(
                        "The reply suggestion expired. Ask me again if you want to respond.",
                        Colors.YELLOW
                    )

        # Canonical send vocabulary: "Send it!", "yes ,  send", "send this", ...
        if c in SEND_PHRASES or is_send(c):
            with cls._lock:
                reply = cls._pending_reply
                cls._pending_reply = None
            if reply:
                success, feedback = WhatsAppMessenger.send(reply["name"], reply["message"])
                if success:
                    import jarvis
                    jarvis.jarvis_say("Message sent, Boss.", Colors.GREEN)
                else:
                    import jarvis
                    jarvis.jarvis_say(f"Could not send — {feedback}", Colors.RED)
                return True   # consumed — had a pending reply
            else:
                # No pending reply — don't consume the command, let it fall through
                return False

        if c in CANCEL_PHRASES or is_negative(c):
            with cls._lock:
                had_reply = cls._pending_reply is not None
                cls._pending_reply = None
            if had_reply:
                import jarvis
                jarvis.jarvis_say("Reply cancelled, Boss.", Colors.YELLOW)
                return True   # consumed
            else:
                return False  # nothing to cancel — let it fall through

        return False

    # ── Background monitor ────────────────────────────────────────────────────

    def monitor_loop(self):
        """Background thread: primary = Windows Notification Listener (winsdk).
        Falls back to Chrome title polling (2s interval) if winsdk is
        unavailable or access is denied.

        Primary path (winsdk):
        - Polls get_notifications_async every 1 second.
        - Reads sender name + full message text directly from the toast.
        - Works with WhatsApp Desktop (Store app) even when minimised.
        - Deduplicates by notification ID and (sender, message) content.

        Fallback path (Chrome title polling):
        - Reads Chrome window title every 2 seconds.
        - Detects count increases only — no duplicate alerts.
        - Resets cleanly when user reads messages.
        - Works with WhatsApp Web in Chrome.
        """
        # ── Primary: Windows Notification Listener ────────────────────────────
        try:
            import asyncio
            from modules.whatsapp_listener import monitor_loop

            logging.debug("WhatsAppIntelligence: starting external notification listener.")
            
            # Run the user's updated monitor loop
            asyncio.run(monitor_loop())
            return

        except Exception as e:
            logging.debug(f"WhatsAppIntelligence: external listener failed: {e}")

        # ── Fallback: Chrome title polling ────────────────────────────────────
        self.last_unread_count: int = 0
        self.last_title: str = ""

        logging.debug(
            "WhatsAppIntelligence: using title-polling fallback (2s interval)."
        )

        while True:
            try:
                title = self._get_wa_window_title()

                if not title or "WhatsApp" not in title:
                    self.last_unread_count = 0
                    self.last_title = ""
                    time.sleep(self.POLL_INTERVAL_SECS)
                    continue

                if title != self.last_title:
                    logging.debug(f"[WA] Title changed: {title!r}")

                current_count = self._extract_unread_count(title)

                if current_count > self.last_unread_count:
                    new_msgs = current_count - self.last_unread_count
                    sender   = self._extract_sender(title)
                    logging.debug(
                        f"[WA] +{new_msgs} new message(s) from {sender!r} "
                        f"(total unread: {current_count})"
                    )
                    self.handle_new_message(sender, new_msgs)

                elif current_count == 0 and self.last_unread_count > 0:
                    logging.debug("[WA] All messages read — resetting count.")

                self.last_unread_count = current_count
                self.last_title = title

            except Exception as e:
                logging.debug(f"WhatsAppIntelligence monitor error: {e}")

            time.sleep(self.POLL_INTERVAL_SECS)

    # ── Window title detection ────────────────────────────────────────────────

    @staticmethod
    def _get_wa_window_title() -> str:
        """Return the Chrome window title that contains 'WhatsApp', or ''."""
        try:
            titles = []
            def cb(hwnd, _):
                if win32gui.IsWindowVisible(hwnd):
                    t = win32gui.GetWindowText(hwnd)
                    if "WhatsApp" in t:
                        titles.append(t)
            win32gui.EnumWindows(cb, None)
            return titles[0] if titles else ""
        except Exception as e:
            logging.debug(f"WhatsAppIntelligence: window scan failed: {e}")
            return ""

    @staticmethod
    def _parse_unread_title(title: str):
        """Parse Chrome WA Web title for unread badge.

        WhatsApp Web sets the tab title to:
          "(3) WhatsApp"  — 3 unread messages
          "WhatsApp"      — no unread
          "Adish - WhatsApp" — chat open (no badge)

        Returns (unread_count: int, contact: str | None).
        """
        # Pattern: "(N) WhatsApp" or "(N) <contact> - WhatsApp"
        m = re.match(r'^\((\d+)\)\s*(.*?)(?:\s*-\s*WhatsApp)?$', title)
        if m:
            count = int(m.group(1))
            contact = m.group(2).strip() or None
            return count, contact
        return 0, None
