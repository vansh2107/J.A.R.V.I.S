import logging
import threading
import time
from typing import Any, Dict, List, Optional
from core.agent import Agent
from core.event_bus import bus

# Import modular vision systems
from vision.monitor import ScreenMonitor
from vision.accessibility import AccessibilityScanner
from vision.ocr import OCREngine
from vision.context import VisualContextAnalyzer
from vision.memory import ScreenshotMemory
from vision.ai_brain import AIBrain
from vision.config import Config

class VisionAgent(Agent):
    """
    Main Vision Agent responsible for screen understanding, OCR, 
    UI interpretation, and visual context extraction.
    """
    
    def __init__(self):
        super().__init__("vision")
        self.monitor = ScreenMonitor(interval=Config.MONITOR_INTERVAL)
        self.ocr = OCREngine()
        self.memory = ScreenshotMemory()
        self.brain = AIBrain()
        self.scanner = AccessibilityScanner()
        self.analyzer = VisualContextAnalyzer()
        
        self.last_context = {}
        self._analysis_lock = threading.Lock()

    def start(self):
        """Starts the vision system."""
        self.running = True
        self.monitor.start()
        # Subscribe to relevant events
        bus.subscribe("UserRequestedVisualAnalysis", self._on_user_analysis_request)
        bus.subscribe("AppChanged", self._on_app_changed)
        
        # Start background context update thread
        threading.Thread(target=self._context_update_loop, daemon=True, name="VisionContextLoop").start()

    def stop(self):
        """Stops the vision system."""
        self.running = False
        self.monitor.stop()

    def _context_update_loop(self):
        """Periodically updates visual context without heavy processing."""
        while self.running:
            try:
                # Only analyze if system is not busy with a high-priority task
                if not self._analysis_lock.locked():
                    self._update_visual_context()
            except Exception as e:
                logging.debug(f"Vision: Context loop error: {e}")
            time.sleep(10) # Low frequency update

    def _update_visual_context(self):
        """Performs a lightweight visual context analysis."""
        with self._analysis_lock:
            # 1. Get latest snapshot
            b64 = self.monitor.get_latest()
            if not b64: return
            
            # 2. Get active window title from context (inferred here for now)
            try:
                import pygetwindow as gw
                win = gw.getActiveWindow()
                title = win.title if win else "Unknown"
            except: title = "Unknown"
            
            # 3. Quick OCR on the center or whole screen if needed
            # For context, we might skip full OCR and use title + UI tree
            ui_tree = self.scanner.get_active_window_tree()
            
            # 4. Infer workflow
            context = self.analyzer.infer_workflow(title, ui_tree, "")
            
            if context["workflow"] != self.last_context.get("workflow"):
                self.last_context = context
                bus.publish("VisualContextChanged", context)

    def _on_user_analysis_request(self, data: Dict[str, Any]):
        """Triggered when user asks "what's on my screen" or similar."""
        query = data.get("query", "Describe the screen")
        result = self.handle_task({"action": "analyze_screen", "query": query})
        bus.publish("voice_output", {"text": result.get("result")})

    def _on_app_changed(self, data: Dict[str, Any]):
        """Immediate context update when app switches."""
        threading.Thread(target=self._update_visual_context, daemon=True).start()

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """Handles visual tasks from the orchestrator."""
        action = task.get("action")
        
        if action == "analyze_screen":
            query = task.get("query", "What is on the screen?")
            b64 = self.monitor.get_latest() or self.monitor.get_latest_with_grid()[0]
            response = self.brain.analyze_screen(b64, query)
            return {"result": response, "confidence": 0.9, "source": "ai_vision"}
            
        elif action == "read_text" or action == "ocr":
            b64 = self.monitor.get_latest()
            if b64:
                img = self.ocr.b64_to_image(b64)
                text = self.ocr.extract_text(img)
                return {"result": text, "confidence": 0.8, "source": "tesseract"}
                
        elif action == "find_element":
            description = task.get("description")
            # Try accessibility tree first
            elements = self.scanner.find_elements_by_name(description)
            if elements:
                return {"result": elements[0], "confidence": 1.0, "source": "accessibility_tree"}
            
            # Fallback to visual grounding via AI
            b64, w, h = self.monitor.get_latest_with_grid()
            result = self.brain.find_element(b64, description)
            return {"result": result, "confidence": result.get("confidence", 0.7), "source": "visual_grounding"}

        elif action == "get_active_elements":
            elements = self.scanner.get_active_window_tree()
            return {"result": elements, "confidence": 1.0, "source": "accessibility_tree"}

        return {"result": None, "confidence": 0.0}

# Singleton instance
vision_agent = VisionAgent()
