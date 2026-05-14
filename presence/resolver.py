import time
from typing import Tuple, Dict, Any
from .models import PresenceState

class StateResolver:
    """
    Resolves the current presence state based on aggregated signals
    using deterministic weighted heuristics.
    """
    def __init__(self):
        # Known application categories for deterministic mapping
        self.coding_apps = ["vscode", "pycharm", "intellij", "sublime", "vim", "cursor"]
        self.gaming_apps = ["steam", "epicgames", "cyberpunk", "csgo", "valorant", "league of legends"]
        self.meeting_apps = ["zoom", "teams", "meet", "slack calls", "webex"]
        
    def resolve_state(self, snapshot: Dict[str, Any]) -> Tuple[PresenceState, float, str, Dict[str, Any]]:
        """
        Determines the current state based on recent activity and environment metadata.
        Returns: (state, confidence_score, active_device, metadata)
        """
        now = time.time()
        
        # Calculate active statuses based on recency
        desktop_active = (now - snapshot["desktop_last_activity"]) < 300 # 5 minutes threshold
        desktop_idle_time = snapshot["desktop_idle_duration"]
        if desktop_idle_time > 300:
            desktop_active = False
            
        mobile_active = (now - snapshot["mobile_last_activity"]) < 300 or snapshot["mobile_screen_unlocked"]
        
        # Determine active device
        active_device = "none"
        if desktop_active and mobile_active:
            # Pick whichever was more recently interacted with
            if snapshot["desktop_last_activity"] > snapshot["mobile_last_activity"]:
                active_device = "desktop"
            else:
                active_device = "mobile"
        elif desktop_active:
            active_device = "desktop"
        elif mobile_active:
            active_device = "mobile"
            
        # Default initialization
        state = PresenceState.AWAY
        confidence = 0.5
        metadata = {}
        
        active_window_lower = str(snapshot["desktop_active_window"]).lower()
        
        # Priority 1: Meeting Mode (Incoming calls or meeting applications)
        is_meeting_app = any(m in active_window_lower for m in self.meeting_apps)
        if is_meeting_app or snapshot["mobile_incoming_call"]:
            metadata = {
                "app": active_window_lower if is_meeting_app else "incoming_call",
                "mobile_call": snapshot["mobile_incoming_call"]
            }
            return PresenceState.MEETING_MODE, 0.9, active_device, metadata
        
        # Priority 2: Gaming (Fullscreen + known gaming apps)
        if snapshot["desktop_fullscreen"] and any(g in active_window_lower for g in self.gaming_apps):
            return PresenceState.GAMING, 0.9, "desktop", {"app": active_window_lower}
            
        # Priority 3: Coding (Desktop active + known coding IDE + recent input)
        is_coding_app = any(c in active_window_lower for c in self.coding_apps)
        if desktop_active and is_coding_app and (snapshot["desktop_keyboard_active"] or snapshot["desktop_mouse_active"]):
            return PresenceState.CODING, 0.85, "desktop", {"app": active_window_lower}
            
        # Priority 4: Watching Media (Fullscreen + media content, typically with little input)
        if snapshot["desktop_browser_media"] and snapshot["desktop_fullscreen"] and not snapshot["desktop_keyboard_active"]:
            return PresenceState.WATCHING_MEDIA, 0.8, "desktop", {"app": active_window_lower}
            
        # Priority 5: Active states based on generic interaction
        if desktop_active:
            state = PresenceState.DESKTOP_ACTIVE
            confidence = 0.7
            if snapshot["desktop_keyboard_active"] or snapshot["desktop_mouse_active"]:
                state = PresenceState.ACTIVE
                confidence = 0.8
                
        if mobile_active:
            # If the user is only using mobile or mobile was the most recent device
            if not desktop_active or active_device == "mobile":
                state = PresenceState.MOBILE_ACTIVE
                confidence = 0.8
                
        # Priority 6: Inactive states
        if not desktop_active and not mobile_active:
            # Find time since the *latest* activity anywhere
            time_since_any_activity = min(
                now - snapshot["desktop_last_activity"], 
                now - snapshot["mobile_last_activity"]
            )
            
            if time_since_any_activity > 3600: # 1 hour
                state = PresenceState.AWAY
                confidence = 0.9
            elif time_since_any_activity > 600: # 10 mins
                state = PresenceState.AFK
                confidence = 0.8
            else:
                state = PresenceState.IDLE
                confidence = 0.7
                
        metadata["last_active_device"] = active_device
        return state, confidence, active_device, metadata
