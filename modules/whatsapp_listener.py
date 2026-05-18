# ============================================================
# WHATSAPP NOTIFICATION READER + AUTO REPLY SUGGESTER
# ============================================================
#
# WINDOWS ONLY — Python 3.10+
#
# All speech goes through jarvis_say_sync() so output is
# strictly sequential and never overlaps with other JARVIS
# speech. The monitor_loop() is only started by
# StartupOrchestrator._stage_background() — AFTER boot
# completes — so it can never fire during the startup sequence.
# ============================================================

import asyncio
import logging

from winsdk.windows.ui.notifications.management import (
    UserNotificationListener,
    UserNotificationListenerAccessStatus,
)


# ── Speech helper ─────────────────────────────────────────────────────────────

def _say(text: str) -> None:
    """Route speech through JARVIS's synchronous TTS so it never overlaps."""
    try:
        from jarvis import jarvis_say_sync
        jarvis_say_sync(text, "")
    except Exception as exc:
        # Absolute fallback — print only, no crash
        print(f"JARVIS: {text}")
        logging.debug(f"whatsapp_listener._say fallback: {exc}")


# ── Reply generator ───────────────────────────────────────────────────────────

def generate_reply(sender: str, message: str) -> str:
    """Generate a short, context-aware reply suggestion using AI.

    Uses the same Groq/xAI endpoint as the rest of JARVIS.
    Falls back to a simple keyword match if the API is unavailable.
    """
    import os, requests

    api_key = os.getenv("XAI_API_KEY")
    if api_key:
        endpoint = (
            "https://api.groq.com/openai/v1/chat/completions"
            if api_key.startswith("gsk_")
            else "https://api.x.ai/v1/chat/completions"
        )
        model = "llama-3.3-70b-versatile" if api_key.startswith("gsk_") else "grok-beta"

        prompt = (
            f"You are helping draft a short WhatsApp reply.\n"
            f"Sender: {sender}\n"
            f"Their message: \"{message}\"\n\n"
            f"Write ONE short, natural, casual reply (max 12 words). "
            f"No quotes, no explanation, just the reply text."
        )
        try:
            from core.http_service import CentralHTTPService
            resp = CentralHTTPService.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 40,
                },
                timeout=8,
            )
            if resp.status_code == 200:
                reply = resp.json()["choices"][0]["message"]["content"].strip()
                # Strip surrounding quotes if the model added them
                reply = reply.strip('"').strip("'")
                return reply
        except Exception as exc:
            logging.debug(f"whatsapp_listener: AI reply failed: {exc}")

    # ── Keyword fallback (no API key or network error) ────────────────────────
    msg = message.lower()
    if "where" in msg:
        return "I'm on my way."
    if "call" in msg:
        return "I'll call you shortly."
    if "urgent" in msg:
        return "Understood. Checking now."
    if "ok" in msg or "okay" in msg:
        return "Alright."
    if "?" in message:
        return "Let me check and get back to you."
    return "Got it, will respond soon."


# ── Access request ────────────────────────────────────────────────────────────

async def request_access() -> UserNotificationListenerAccessStatus:
    listener = UserNotificationListener.current
    return await listener.request_access_async()


# ── Main monitor loop ─────────────────────────────────────────────────────────

async def monitor_loop() -> None:
    """
    Poll Windows notification listener for WhatsApp toasts.

    Boot gate: this coroutine is only ever called from
    WhatsAppIntelligence.monitor_loop() which is started by
    StartupOrchestrator._stage_background() — i.e. after
    "Ready when you are, Boss." has already been spoken.
    No additional boot check is needed here.
    """
    access = await request_access()

    if access != UserNotificationListenerAccessStatus.ALLOWED:
        logging.warning(
            "whatsapp_listener: notification access denied. "
            "Enable it in Settings → Privacy & Security → Notifications."
        )
        return

    logging.debug("whatsapp_listener: notification listener active.")

    seen: set = set()

    while True:
        try:
            listener = UserNotificationListener.current
            notifications = await listener.get_notifications_async(0)

            for notification in notifications:
                notif_id = notification.id
                if notif_id in seen:
                    continue
                seen.add(notif_id)

                try:
                    app_name = notification.app_info.display_info.display_name
                except Exception:
                    continue

                if "WhatsApp" not in app_name:
                    continue

                try:
                    texts = []
                    for binding in notification.notification.visual.bindings:
                        for item in binding.get_text_elements():
                            texts.append(item.text)

                    if len(texts) >= 2:
                        sender  = texts[0]
                        message = texts[1]

                        # Route through WhatsAppIntelligence so the reply
                        # suggestion uses AI and respects the pending-reply state.
                        # Run in a thread so the blocking AI call doesn't freeze
                        # the async event loop.
                        try:
                            from jarvis import WhatsAppIntelligence
                            import threading as _threading
                            _threading.Thread(
                                target=WhatsAppIntelligence.handle_new_message,
                                args=(sender, 1, message),
                                daemon=True,
                            ).start()
                        except Exception:
                            # Fallback: just announce without suggestion
                            _say(f"New WhatsApp message from {sender}: {message}")

                except Exception as exc:
                    logging.debug(f"whatsapp_listener: error reading notification: {exc}")

        except Exception as exc:
            logging.debug(f"whatsapp_listener: poll error: {exc}")

        await asyncio.sleep(2)


# ── Standalone entry point ────────────────────────────────────────────────────

if __name__ == "__main__":
    asyncio.run(monitor_loop())
