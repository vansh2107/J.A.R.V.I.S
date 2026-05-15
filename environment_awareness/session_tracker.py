import time
import logging
import uuid
from core.event_bus import bus, Event
from .environment_events import EnvTopics
from .environment_models import SessionInfo

class SessionTracker:
    """Tracks active user sessions (coding, gaming, etc.) (Phase 2)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.SessionTracker")
        self.current_session = None
        self.session_history = []

    def start(self):
        bus.subscribe(EnvTopics.ACTIVITY_CLASSIFIED, self._on_activity)
        bus.subscribe(EnvTopics.PRESENCE_CHANGED, self._on_presence)
        self.logger.info("Session Tracker started")

    def stop(self):
        if self.current_session:
            self._end_session()
        bus.unsubscribe(EnvTopics.ACTIVITY_CLASSIFIED, self._on_activity)
        bus.unsubscribe(EnvTopics.PRESENCE_CHANGED, self._on_presence)

    def _on_activity(self, event: Event):
        activity_name = event.payload.get("name")
        confidence = event.payload.get("confidence", 0)
        
        if confidence < 0.6 or activity_name == "unknown":
            return

        if not self.current_session:
            self._start_session(activity_name)
        elif self.current_session.type != activity_name:
            # Only switch if confidence is very high or current session is short
            if confidence > 0.8:
                self._end_session()
                self._start_session(activity_name)

    def _on_presence(self, event: Event):
        presence = event.payload.get("to")
        if presence in ("away", "asleep") and self.current_session:
            self._end_session()

    def _start_session(self, session_type):
        self.current_session = SessionInfo(
            id=str(uuid.uuid4())[:8],
            type=session_type,
            start_time=time.time()
        )
        bus.publish(EnvTopics.SESSION_STARTED, self.current_session.__dict__)
        self.logger.info(f"Session started: {session_type}")

    def _end_session(self):
        if not self.current_session:
            return
            
        self.current_session.duration = time.time() - self.current_session.start_time
        # Only log sessions longer than 2 minutes
        if self.current_session.duration > 120:
            self.session_history.append(self.current_session)
            bus.publish(EnvTopics.SESSION_ENDED, self.current_session.__dict__)
            self.logger.info(f"Session ended: {self.current_session.type} ({int(self.current_session.duration/60)} mins)")
        
        self.current_session = None
