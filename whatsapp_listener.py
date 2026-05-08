"""
whatsapp_listener.py — Windows Notification Listener + AI Reply Suggester (JARVIS)
====================================================================================

Reads real Windows toast notifications directly from the OS notification
centre — no Chrome title polling, no OCR, no screenshots.

Works with:
  - WhatsApp Desktop (Microsoft Store app)   ← primary target
  - Chrome showing WhatsApp Web notifications ← also supported

Features:
  - Detect WhatsApp notifications in real-time
  - Read message aloud via JARVIS speak()
  - AI-powered reply suggestions via Groq (llama-3.3-70b-versatile)
  - Personalised quick-reply map for known contacts
  - Group chat support
  - Deduplication by notification ID and content

Requirements:
    pip install winrt-Windows.UI.Notifications winrt-Windows.UI.Notifications.Management
    pip install groq python-dotenv

Fallback:
    pip install winsdk   (used automatically if winrt is unavailable)

Limitations:
  - Muted chats do NOT generate Windows notifications.
  - Notification content is only available while the toast is in the
    Windows Action Centre. Once dismissed it cannot be retrieved.
  - Requires Windows 10 1803+ and notification access granted by the user:
      Settings → System → Notifications → Notification access for apps
"""

import asyncio
import logging
import os
from collections import deque
from typing import Callable, Optional

from dotenv import load_dotenv
from colors import Colors

load_dotenv()

# ── Package availability — try winrt first, fall back to winsdk ───────────────
_WINRT_AVAILABLE  = False
_WINSDK_AVAILABLE = False

try:
    from winrt.windows.ui.notifications.management import (
        UserNotificationListener,
        UserNotificationListenerAccessStatus,
    )
    from winrt.windows.ui.notifications import NotificationKinds
    _WINRT_AVAILABLE = True
except ImportError:
    pass

if not _WINRT_AVAILABLE:
    try:
        from winsdk.windows.ui.notifications.management import (
            UserNotificationListener,
            UserNotificationListenerAccessStatus,
        )
        from winsdk.windows.ui.notifications import NotificationKinds
        _WINSDK_AVAILABLE = True
    except ImportError:
        pass

# Public flag — checked by JarvisEngine to decide whether to start the listener
WINRT_AVAILABLE = _WINRT_AVAILABLE or _WINSDK_AVAILABLE

# ── App name keywords — notifications from these apps are processed ───────────
_ACCEPTED_APPS = (
    "whatsapp",   # WhatsApp Desktop (Store app)
    "chrome",     # Google Chrome showing WhatsApp Web notifications
)

# Toast binding template used by WhatsApp
_TOAST_TEMPLATE = "ToastGeneric"

# Poll interval in seconds
_POLL_INTERVAL = 1.0

# Maximum seen-IDs cache size before clearing
_MAX_SEEN = 200

# Personalised quick replies — checked BEFORE AI generation (instant, no API call)
_PERSONAL_REPLIES: dict[str, str] = {
    # "contact_name_lowercase": "reply text",
    # e.g. "adish": "bhai aa ja 😂",
}


# ==============================================================================
# AI REPLY GENERATION
# ==============================================================================

def generate_reply(sender: str, message: str) -> Optional[str]:
    """Generate a short, casual AI reply suggestion using Groq.

    Priority order:
      1. Personalised quick-reply map (_PERSONAL_REPLIES) — instant, no API
      2. Groq AI (llama-3.3-70b-versatile) — context-aware, natural reply
      3. None — if Groq is unavailable or fails

    Args:
        sender:  Contact name (e.g. "Adish", "FF Squad")
        message: The received message text

    Returns:
        A short reply string (≤ 15 words), or None on failure.
    """
    # ── 1. Personalised quick reply ───────────────────────────────────────────
    quick = _PERSONAL_REPLIES.get(sender.lower().strip())
    if quick:
        return quick

    # ── 2. Groq AI reply ──────────────────────────────────────────────────────
    api_key = os.getenv("GROQ_API_KEY") or os.getenv("XAI_API_KEY")
    if not api_key:
        logging.debug("generate_reply: no GROQ_API_KEY found, skipping AI reply.")
        return None

    # Use Groq if key starts with gsk_, otherwise try xAI endpoint
    if api_key.startswith("gsk_"):
        endpoint = "https://api.groq.com/openai/v1/chat/completions"
        model    = "llama-3.3-70b-versatile"
    else:
        endpoint = "https://api.x.ai/v1/chat/completions"
        model    = "grok-beta"

    try:
        import requests as _req

        system_prompt = (
            "You are a helpful assistant that generates short, casual WhatsApp replies. "
            "Rules:\n"
            "- Keep it under 15 words\n"
            "- Sound natural and human, not robotic\n"
            "- Match the tone of the incoming message (casual = casual, urgent = direct)\n"
            "- No emojis unless the message had them\n"
            "- Return ONLY the reply text — no quotes, no explanation"
        )

        user_prompt = (
            f"Sender: {sender}\n"
            f"Their message: {message}\n\n"
            f"Write a short WhatsApp reply:"
        )

        response = _req.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type":  "application/json",
            },
            json={
                "model":       model,
                "messages":    [
                    {"role": "system", "content": system_prompt},
                    {"role": "user",   "content": user_prompt},
                ],
                "temperature": 0.7,
                "max_tokens":  60,
            },
            timeout=8,
        )

        if response.status_code == 200:
            reply = response.json()["choices"][0]["message"]["content"].strip()
            # Strip surrounding quotes if model added them
            reply = reply.strip('"').strip("'").strip()
            # Hard cap at 15 words
            words = reply.split()
            return " ".join(words[:15])

        logging.debug(f"generate_reply: Groq returned {response.status_code}: {response.text[:100]}")

    except Exception as e:
        logging.debug(f"generate_reply: AI call failed: {e}")

    return None


# ==============================================================================
# INTERNAL HELPERS
# ==============================================================================

def _is_accepted_app(notification) -> bool:
    """Return True if the notification comes from WhatsApp or Chrome."""
    try:
        name = notification.app_info.display_info.display_name.lower()
        return any(kw in name for kw in _ACCEPTED_APPS)
    except Exception:
        return False


def _extract_texts(notification) -> list:
    """Extract all non-empty text strings from the ToastGeneric binding.

    Returns a list of strings, e.g. ["Adish", "bhai kab aayega"].
    Returns [] on any error or if the binding is missing.
    """
    try:
        binding = notification.notification.visual.get_binding(_TOAST_TEMPLATE)
        if binding:
            return [t.text for t in binding.get_text_elements() if t.text]
    except Exception as e:
        logging.debug(f"whatsapp_listener: text extraction error: {e}")
    return []


def _parse_notification(texts: list) -> tuple:
    """Parse text elements into (sender, message, group_name).

    WhatsApp Desktop toast formats
    ──────────────────────────────
    Direct message:
        texts[0] = "Adish"
        texts[1] = "bhai kab aayega"
        → sender="Adish", message="bhai kab aayega", group=None

    Group message:
        texts[0] = "FF Squad"           ← group name
        texts[1] = "Adish: bhai aa ja"  ← "Sender: message"
        → sender="Adish", message="bhai aa ja", group="FF Squad"

    Chrome / WhatsApp Web toast:
        texts[0] = "Adish"
        texts[1] = "where are you"
        → same as direct message

    Fallback (only one text element):
        texts[0] = "WhatsApp"
        → sender="WhatsApp", message="", group=None
    """
    if not texts:
        return None, None, None

    if len(texts) == 1:
        return texts[0].strip(), "", None

    title = texts[0].strip()   # sender name OR group name
    body  = texts[1].strip()   # message OR "Sender: message"

    # Detect group chat: body contains "Name: text" pattern
    if ": " in body:
        colon_idx = body.index(": ")
        potential_sender = body[:colon_idx].strip()
        if len(potential_sender) <= 30 and "\n" not in potential_sender:
            return potential_sender, body[colon_idx + 2:].strip(), title

    # Direct message
    return title, body, None


# ==============================================================================
# MAIN ASYNC LISTENER
# ==============================================================================

async def listen_notifications(callback: Callable[[str, str], None]):
    """Poll Windows toast notifications and call callback(sender, message)
    for every new WhatsApp or Chrome-WhatsApp-Web notification.

    For group chats the callback receives:
        sender  = person who sent the message
        message = "[GroupName] message text"

    Runs indefinitely. Designed to be called with asyncio.run() in a
    daemon thread:

        threading.Thread(
            target=lambda: asyncio.run(listen_notifications(cb)),
            daemon=True
        ).start()

    Args:
        callback: Called with (sender: str, message: str).
                  Invoked from the asyncio thread — blocking work (speak,
                  send) should be dispatched to a separate daemon thread
                  inside the callback.
    """
    if not WINRT_AVAILABLE:
        import sys
        print(
            f"{Colors.RED}[JARVIS]{Colors.END} WhatsApp notification listener unavailable.\n"
            f"  Install with: {Colors.YELLOW}pip install winrt-Windows.UI.Notifications "
            f"winrt-Windows.UI.Notifications.Management{Colors.END}",
            file=sys.stderr
        )
        return

    listener = UserNotificationListener.current

    # ── Request notification access ───────────────────────────────────────────
    try:
        access = await listener.request_access_async()
    except Exception as e:
        logging.debug(f"whatsapp_listener: request_access_async failed: {e}")
        print(
            f"{Colors.RED}[WA]{Colors.END} Could not request notification access. "
            f"Ensure {Colors.YELLOW}'Notification access'{Colors.END} is enabled in Windows Settings."
        )
        return

    if access != UserNotificationListenerAccessStatus.ALLOWED:
        print(
            f"{Colors.RED}[WA]{Colors.END} Notification access denied.\n"
            f"  Enable in: {Colors.YELLOW}Settings → System → Notifications → "
            f"Notification access for apps{Colors.END}"
        )
        logging.warning("whatsapp_listener: notification access denied.")
        return

    backend = "winrt" if _WINRT_AVAILABLE else "winsdk"
    print(f"{Colors.GREEN}[WA]{Colors.END} WhatsApp listener active "
          f"{Colors.DIM}({backend}){Colors.END}. "
          f"Watching: {Colors.CYAN}{', '.join(_ACCEPTED_APPS)}{Colors.END}")
    logging.debug(f"whatsapp_listener: access granted via {backend}, polling every {_POLL_INTERVAL}s.")

    # ── Poll loop ─────────────────────────────────────────────────────────────
    seen_ids: set = set()
    recent: deque = deque(maxlen=10)   # content-level dedup

    while True:
        try:
            notifications = await listener.get_notifications_async(
                NotificationKinds.TOAST
            )

            for notif in notifications:
                nid = notif.id

                if nid in seen_ids:
                    continue
                seen_ids.add(nid)

                if not _is_accepted_app(notif):
                    continue

                texts = _extract_texts(notif)
                if not texts:
                    continue

                sender, message, group = _parse_notification(texts)
                if not sender:
                    continue

                full_message = f"[{group}] {message}" if group else message

                # Content-level dedup
                key = (sender, full_message)
                if key in recent:
                    logging.debug(f"whatsapp_listener: duplicate skipped: {key}")
                    continue
                recent.append(key)

                logging.debug(
                    f"whatsapp_listener: sender={sender!r}  "
                    f"message={full_message!r}  group={group!r}"
                )

                try:
                    callback(sender, full_message)
                except Exception as e:
                    logging.debug(f"whatsapp_listener: callback error: {e}")

            if len(seen_ids) > _MAX_SEEN:
                seen_ids.clear()

        except Exception as e:
            logging.debug(f"whatsapp_listener: poll error: {e}")

        await asyncio.sleep(_POLL_INTERVAL)


# ==============================================================================
# STANDALONE ENTRY POINT
# Run directly:  python whatsapp_listener.py
# When imported by jarvis.py, this block is skipped entirely.
# ==============================================================================

if __name__ == "__main__":
    import sys

    # ── Minimal TTS for standalone mode ──────────────────────────────────────
    # Uses pyttsx3 if available, otherwise prints only.
    def _standalone_speak(text: str):
        print(f"\nJARVIS: {text}")
        try:
            import pyttsx3
            _e = pyttsx3.init()
            _e.setProperty("rate", 175)
            _e.say(text)
            _e.runAndWait()
        except Exception:
            pass  # text-only fallback

    # ── Callback: fires for every new WhatsApp notification ──────────────────
    def _on_message(sender: str, message: str):
        # Detect group chat prefix set by _parse_notification
        is_group   = message.startswith("[") and "] " in message
        group_name = None
        actual_msg = message
        if is_group:
            end        = message.index("] ")
            group_name = message[1:end]
            actual_msg = message[end + 2:]

        print("\n================================================")
        print(f"FROM    : {sender}")
        if group_name:
            print(f"GROUP   : {group_name}")
        print(f"MESSAGE : {actual_msg}")

        # Read aloud
        if group_name:
            _standalone_speak(
                f"New WhatsApp message in {group_name} from {sender}"
            )
        else:
            _standalone_speak(f"New WhatsApp message from {sender}")
        _standalone_speak(actual_msg)

        # AI reply suggestion
        suggestion = generate_reply(sender, actual_msg)
        if suggestion:
            print(f"\nSuggested Reply: {suggestion}")
            _standalone_speak("Suggested reply is")
            _standalone_speak(suggestion)
        else:
            print("\nNo reply suggestion available.")

        print("================================================")

    # ── Check availability ────────────────────────────────────────────────────
    if not WINRT_AVAILABLE:
        print(
            f"{Colors.RED}[ERROR]{Colors.END} winrt / winsdk not installed.\n"
            f"  Run: pip install winrt-Windows.UI.Notifications "
            f"winrt-Windows.UI.Notifications.Management"
        )
        sys.exit(1)

    print("\n================================================")
    print("  JARVIS WHATSAPP NOTIFICATION SYSTEM ONLINE")
    print("  Waiting for notifications...")
    print("================================================\n")

    asyncio.run(listen_notifications(_on_message))
