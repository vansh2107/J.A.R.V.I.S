import logging
import asyncio
import threading
from typing import Any, Dict
from core.agent import Agent
from core.event_bus import bus
from winsdk.windows.ui.notifications.management import UserNotificationListener, UserNotificationListenerAccessStatus

class NotificationAgent(Agent):
    """
    Agent responsible for monitoring system notifications and alerting the orchestrator.
    Focuses on WhatsApp and other high-priority apps.
    """
    
    def __init__(self):
        super().__init__("notification")
        self.seen_ids = set()

    def start(self):
        self.running = True
        threading.Thread(target=self._run_monitor, daemon=True, name="NotificationMonitor").start()

    def stop(self):
        self.running = False

    def _run_monitor(self):
        asyncio.run(self._monitor_loop())

    async def _monitor_loop(self):
        listener = UserNotificationListener.current
        access = await listener.request_access_async()
        
        if access != UserNotificationListenerAccessStatus.ALLOWED:
            logging.warning("Notification Agent: Access denied. Please enable in Windows Settings.")
            return

        while self.running:
            try:
                notifications = await listener.get_notifications_async(0)
                for notification in notifications:
                    if notification.id in self.seen_ids:
                        continue
                    
                    self.seen_ids.add(notification.id)
                    app_name = notification.app_info.display_info.display_name
                    
                    # Ambient Intelligence: Check if we can interrupt the user
                    from core.ambient import ambient
                    if not ambient.can_interrupt(urgency="normal"):
                        if "WhatsApp" in app_name:
                            logging.info(f"Notification Agent: Suppressed {app_name} notification due to ambient state.")
                            # Still publish but marked as 'deferred'
                            bus.publish("NotificationDeferred", {"app": app_name})
                        continue

                    if "WhatsApp" in app_name:
                        visual = notification.notification.visual
                        texts = [item.text for binding in visual.bindings for item in binding.get_text_elements()]
                        
                        if len(texts) >= 2:
                            sender, message = texts[0], texts[1]
                            bus.publish("notification_received", {
                                "source": "whatsapp",
                                "sender": sender,
                                "message": message
                            })
                            logging.info(f"Notification Agent: WhatsApp from {sender}")
            except Exception as e:
                logging.debug(f"Notification Agent error: {e}")
            
            await asyncio.sleep(3)

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        # Agent primarily produces events, but could handle filtering logic here
        return {"result": "monitoring", "confidence": 1.0}

# Singleton instance
notification_agent = NotificationAgent()
