import logging
import pyautogui
from typing import Dict, Any, Optional, List
from core.event_bus import bus
from vision.accessibility import AccessibilityScanner
from vision.ai_brain import AIBrain
from vision.monitor import ScreenMonitor

class MultimodalResolver:
    """
    Resolves spoken references (this, that, here) to visual UI elements.
    Combines cursor position, focus, and accessibility data.
    """
    
    def __init__(self):
        self.scanner = AccessibilityScanner()
        self.brain = AIBrain()
        self.monitor = ScreenMonitor() # Assumes it's already running in VisionAgent
        self.grounding_keywords = ["this", "that", "here", "him", "her", "it", "popup", "button", "result", "error"]

    def is_multimodal(self, text: str) -> bool:
        """Check if the user input contains visual references."""
        text = text.lower()
        return any(kw in text for kw in self.grounding_keywords)

    def resolve_reference(self, text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Ground a spoken reference to a specific UI element or coordinate.
        Returns a grounding result with target details and confidence.
        """
        text = text.lower()
        cursor_x, cursor_y = pyautogui.position()
        
        # 1. Resolve "here" or "this" based on cursor
        if "here" in text or "this" in text:
            element = self.scanner.get_element_at_cursor()
            if element:
                logging.info(f"Multimodal: Resolved '{text}' to element: {element['name']}")
                return {
                    "target": element["name"],
                    "type": element["type"],
                    "coords": element["rect"],
                    "source": "accessibility_cursor",
                    "confidence": 0.95
                }
            else:
                # Fallback to raw coordinates
                return {
                    "target": "coordinates",
                    "coords": (cursor_x, cursor_y),
                    "source": "cursor_raw",
                    "confidence": 0.8
                }

        # 2. Semantic Grounding (AI Fallback)
        # If text contains specific semantic references like "popup", "error", "button"
        semantic_targets = ["popup", "error", "button", "result", "message", "tab"]
        for target in semantic_targets:
            if target in text:
                # Capture grid screenshot via event or direct monitor access
                # For now, we'll assume a simplified vision-based search
                try:
                    grid_b64, _, _ = self.monitor.get_latest_with_grid()
                    if grid_b64:
                        ai_res = self.brain.find_element(grid_b64, text)
                        if ai_res.get("found"):
                            return {
                                "target": ai_res.get("description"),
                                "coords": (ai_res["x"], ai_res["y"]),
                                "source": "ai_vision",
                                "confidence": 0.85
                            }
                except:
                    pass

        # 3. Accessibility Tree Search
        elements = self.scanner.get_active_window_tree()
        for el in elements:
            if el["name"] and el["name"].lower() in text:
                return {
                    "target": el["name"],
                    "type": el["type"],
                    "coords": el["rect"],
                    "source": "accessibility_tree",
                    "confidence": 0.9
                }

        return {"target": None, "confidence": 0.0}

class VisualInteractionPlanner:
    """Plans UI actions based on multimodal grounding."""
    
    def plan_action(self, intent: str, grounding: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not grounding.get("target"):
            return None
            
        coords = grounding.get("coords")
        if not coords:
            return None
            
        # Calculate center point
        if len(coords) == 4: # Bounding box (L, T, R, B)
            x = (coords[0] + coords[2]) // 2
            y = (coords[1] + coords[3]) // 2
        else: # Raw coords (X, Y)
            x, y = coords
            
        return {
            "agent": "action",
            "action": intent if intent in ["click", "right_click", "double_click"] else "click",
            "x": x,
            "y": y,
            "description": grounding.get("target"),
            "confidence": grounding.get("confidence", 0.5)
        }

# Global instance
multimodal_resolver = MultimodalResolver()
interaction_planner = VisualInteractionPlanner()
