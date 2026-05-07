"""
whatsapp_listener.py — Windows Notification Listener for WhatsApp (JARVIS)
===========================================================================

Reads real Windows toast notifications directly from the OS notification
centre — no Chrome title polling, no OCR, no screenshots.

Works with:
  - WhatsApp Desktop (Microsoft Store app)   ← primary target
  - Chrome showing WhatsApp Web notifications ← also supported

Requirements:
    pip install winrt-Windows.UI.Notifications winrt-Windows.UI.Notifications.Management

Fallback:
    pip install winsdk   (used automatically if winrt is unavailable)

Limitations:
  - Muted chats do NOT generate Windows notifications — those messages
    will never be detected here.
  - Notification content is only available while the toast is in the
    Windows Action Centre. Once dismissed it cannot be retrieved.
  - Requires Windows 10 1803+ and notification access granted by the user:
      Settings → System → Notifications → Notification access for apps

How it works:
  1. Request notification access from Windows (one-time consent prompt).
  2. Poll get_notifications_async(TOAST) every 1 second.
  3. Filter by app name — accept WhatsApp Desktop AND Chrome.
  4. Extract sender + message text from the ToastGeneric binding.
  5. Deduplicate by notification ID and (sender, message) content.
  6. Call the registered callback(sender, message) for every new message.
"""

import asyncio
import logging
from collections import deque
from typing import Callable, Optional

# ── ANSI Colors ───────────────────────────────────────────────────────────────
class Colors:
    CYAN    = '\033[38;5;45m'
    GREEN   = '\033[38;5;82m'
    RED     = '\033[38;5;196m'
    YELLOW  = '\033[38;5;220m'
    BOLD    = '\033[1m'
    DIM     = '\033[2m'
    END     = '\033[0m'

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
# Case-insensitive substring match against notification.app_info.display_info.display_name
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


# ── Internal helpers ──────────────────────────────────────────────────────────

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
        # Heuristic: sender prefix is short (≤ 30 chars) and has no newlines
        if len(potential_sender) <= 30 and "\n" not in potential_sender:
            return potential_sender, body[colon_idx + 2:].strip(), title

    # Direct message
    return title, body, None


# ── Main async listener ───────────────────────────────────────────────────────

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

    # ── Step 1: Request notification access ──────────────────────────────────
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

    # ── Step 2: Poll loop ─────────────────────────────────────────────────────
    seen_ids: set = set()

    # Content-level dedup — guards against duplicate toasts for the same message
    recent: deque = deque(maxlen=10)

    while True:
        try:
            notifications = await listener.get_notifications_async(
                NotificationKinds.TOAST
            )

            for notif in notifications:
                nid = notif.id

                # ── Dedup by notification ID ──────────────────────────────────
                if nid in seen_ids:
                    continue
                seen_ids.add(nid)

                # ── Filter by app name ────────────────────────────────────────
                if not _is_accepted_app(notif):
                    continue

                # ── Extract text ──────────────────────────────────────────────
                texts = _extract_texts(notif)
                if not texts:
                    continue

                # ── Parse sender / message / group ────────────────────────────
                sender, message, group = _parse_notification(texts)
                if not sender:
                    continue

                # Build the message string passed to the callback
                full_message = f"[{group}] {message}" if group else message

                # ── Content-level dedup ───────────────────────────────────────
                key = (sender, full_message)
                if key in recent:
                    logging.debug(f"whatsapp_listener: duplicate skipped: {key}")
                    continue
                recent.append(key)

                logging.debug(
                    f"whatsapp_listener: ✔ sender={sender!r}  "
                    f"message={full_message!r}  group={group!r}"
                )

                # ── Fire callback ─────────────────────────────────────────────
                try:
                    callback(sender, full_message)
                except Exception as e:
                    logging.debug(f"whatsapp_listener: callback error: {e}")

            # ── Trim seen-IDs cache ───────────────────────────────────────────
            if len(seen_ids) > _MAX_SEEN:
                seen_ids.clear()

        except Exception as e:
            logging.debug(f"whatsapp_listener: poll error: {e}")

        await asyncio.sleep(_POLL_INTERVAL)
