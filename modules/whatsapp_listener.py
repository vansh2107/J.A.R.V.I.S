# ============================================================
# WHATSAPP NOTIFICATION READER + AUTO REPLY SUGGESTER
# ============================================================
#
# FEATURES:
# - Detect WhatsApp notifications
# - Read message aloud
# - Suggest auto replies (template placeholder)
# - Future AI integration ready
#
# WINDOWS ONLY
# Python 3.10+
#
# ============================================================

import time
import pyttsx3
from winsdk.windows.ui.notifications.management import \
    UserNotificationListener, UserNotificationListenerAccessStatus

from winsdk.windows.data.xml.dom import XmlDocument


# ============================================================
# TEXT TO SPEECH
# ============================================================

engine = pyttsx3.init()

engine.setProperty('rate', 175)


def speak(text):
    print(f"\nJARVIS: {text}")

    engine.say(text)
    engine.runAndWait()


# ============================================================
# PLACEHOLDER AI REPLY ENGINE
# ============================================================

def generate_reply(sender, message):

    # ========================================================
    # Replace this later with AI integration
    # ========================================================

    message = message.lower()

    if "where" in message:
        return "I'm on my way."

    elif "call" in message:
        return "I'll call you shortly."

    elif "urgent" in message:
        return "Understood. Checking now."

    elif "ok" in message:
        return "Alright."

    else:
        return "Got it."


# ============================================================
# ACCESS CHECK
# ============================================================

async def request_access():

    listener = UserNotificationListener.current

    access = await listener.request_access_async()

    return access


# ============================================================
# READ NOTIFICATIONS
# ============================================================

async def read_notifications():

    listener = UserNotificationListener.current

    notifications = await listener.get_notifications_async(0)

    for notification in notifications:

        app_name = notification.app_info.display_info.display_name

        # ====================================================
        # FILTER ONLY WHATSAPP
        # ====================================================

        if "WhatsApp" not in app_name:
            continue

        try:
            visual = notification.notification.visual

            bindings = visual.bindings

            texts = []

            for binding in bindings:
                items = binding.get_text_elements()

                for item in items:
                    texts.append(item.text)

            # Typical:
            # texts[0] = Sender
            # texts[1] = Message

            if len(texts) >= 2:

                sender = texts[0]
                message = texts[1]

                print("\n================================================")

                speak(f"WhatsApp message from {sender}: {message}")

                # ============================================
                # AUTO REPLY SUGGESTION
                # ============================================

                suggestion = generate_reply(sender, message)

                speak(f"Suggested reply is: {suggestion}")

                print("================================================")

        except Exception as e:
            print(f"Error reading notification: {e}")


# ============================================================
# MAIN LOOP
# ============================================================

import asyncio


async def monitor_loop():

    access = await request_access()

    if access != UserNotificationListenerAccessStatus.ALLOWED:

        print("\nNotification access denied.")
        print("Enable notification access manually.")

        print("\nGo to:")
        print("Settings -> Privacy & Security -> Notifications")

        return

    print("\n================================================")
    print("JARVIS WHATSAPP NOTIFICATION SYSTEM ONLINE")
    print("Waiting for notifications...")
    print("================================================")

    seen = set()

    while True:

        listener = UserNotificationListener.current

        notifications = await listener.get_notifications_async(0)

        for notification in notifications:

            notif_id = notification.id

            if notif_id in seen:
                continue

            seen.add(notif_id)

            app_name = notification.app_info.display_info.display_name

            if "WhatsApp" not in app_name:
                continue

            try:
                visual = notification.notification.visual

                bindings = visual.bindings

                texts = []

                for binding in bindings:
                    items = binding.get_text_elements()

                    for item in items:
                        texts.append(item.text)

                if len(texts) >= 2:

                    sender = texts[0]
                    message = texts[1]

                    print("\n================================================")

                    # ========================================
                    # READ MESSAGE ALOUD
                    # ========================================

                    speak(f"New WhatsApp message from {sender}: {message}")

                    # ========================================
                    # SUGGEST REPLY
                    # ========================================

                    suggestion = generate_reply(sender, message)

                    speak(f"Suggested reply is: {suggestion}")

                    print("================================================")

            except Exception as e:
                print(f"Error: {e}")

        await asyncio.sleep(2)


# ============================================================
# START
# ============================================================

if __name__ == "__main__":

    asyncio.run(monitor_loop())