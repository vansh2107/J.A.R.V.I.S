import logging
from typing import Dict, Any, List

class VisualContextAnalyzer:
    """
    Infers the user's current workflow and environment using visual cues.
    """
    
    @staticmethod
    def infer_workflow(active_window_title: str, detected_elements: List[Dict[str, Any]], ocr_text: str) -> Dict[str, Any]:
        """
        Combines window title, UI elements, and OCR to determine workflow.
        """
        title_lower = active_window_title.lower()
        ocr_lower = ocr_text.lower()
        
        workflow = "unknown"
        confidence = 0.5
        
        # Heuristics for workflow detection
        if any(x in title_lower for x in ["vscode", "visual studio", "sublime", "pycharm"]):
            workflow = "coding"
            if "error" in ocr_lower or "exception" in ocr_lower:
                workflow = "debugging"
                confidence = 0.9
        elif any(x in title_lower for x in ["chrome", "brave", "edge", "firefox"]):
            workflow = "browsing"
            if "stackoverflow" in ocr_lower or "github" in ocr_lower:
                workflow = "researching_code"
                confidence = 0.8
        elif any(x in title_lower for x in ["spotify", "youtube", "vlc"]):
            workflow = "media_consumption"
            confidence = 0.9
        elif "whatsapp" in title_lower or "discord" in title_lower or "slack" in title_lower:
            workflow = "communication"
            confidence = 0.9
            
        return {
            "workflow": workflow,
            "confidence": confidence,
            "visual_indicators": {
                "title_match": workflow != "unknown",
                "ocr_keywords": [k for k in ["error", "exception", "github", "stackoverflow"] if k in ocr_lower]
            }
        }
