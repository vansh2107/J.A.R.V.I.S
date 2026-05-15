import logging
from core.event_bus import bus, Event

class VisionAwarenessEngine:
    """
    Optional webcam-based awareness for presence, posture, and lighting.
    STRICT PRIVACY: Local-only, explicit opt-in.
    """
    def __init__(self, privacy_manager):
        self.logger = logging.getLogger("EnvAwareness.Vision")
        self.privacy_manager = privacy_manager

    def start(self):
        if not self.privacy_manager.is_allowed("webcam_awareness"):
            self.logger.info("VisionAwarenessEngine disabled by PrivacyBoundaryManager.")
            return
        self.logger.info("VisionAwarenessEngine started (Local-only Inference)")

    def stop(self):
        pass
