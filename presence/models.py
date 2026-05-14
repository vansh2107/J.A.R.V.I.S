from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
import time

class PresenceState(str, Enum):
    ACTIVE = "active"
    IDLE = "idle"
    AFK = "afk"
    CODING = "coding"
    GAMING = "gaming"
    WATCHING_MEDIA = "watching_media"
    MOBILE_ACTIVE = "mobile_active"
    DESKTOP_ACTIVE = "desktop_active"
    AWAY = "away"
    MEETING_MODE = "meeting_mode"

@dataclass
class PresenceContext:
    current_state: PresenceState = PresenceState.AWAY
    previous_state: Optional[PresenceState] = None
    state_start_time: float = field(default_factory=time.time)
    confidence_score: float = 0.0
    active_device: str = "none"
    activity_metadata: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def state_duration(self) -> float:
        if self.state_start_time == 0.0:
            return 0.0
        return time.time() - self.state_start_time
