import logging
from typing import List, Dict, Tuple
from core.event_bus import bus, Event
from .environment_events import EnvTopics
from .environment_models import ActivityProfile

class ActivityClassifier:
    """Infers probable user activity using weighted reasoning (Step 5)."""
    def __init__(self):
        self.logger = logging.getLogger("EnvAwareness.ActivityClassifier")
        
        # Scoring rules: (Keywords, Weight, Activity Label)
        # Weights are relative importance of keywords in title/app
        self.rules = [
            (["vscode", "pycharm", "intellij", "sublime", "vim", "terminal", "powershell", "git", "github"], 0.8, "coding"),
            (["figma", "canva", "photoshop", "illustrator", "design"], 0.8, "designing"),
            (["youtube", "netflix", "hotstar", "vlc", "mpv", "movie"], 0.7, "watching_content"),
            (["spotify", "music", "gaana", "jiosaavn"], 0.6, "listening_to_music"),
            (["word", "docs", "notion", "obsidian", "writing"], 0.7, "writing"),
            (["stackoverflow", "google search", "wikipedia", "claude", "chatgpt", "documentation"], 0.7, "researching"),
            (["steam", "valorant", "minecraft", "game"], 0.9, "gaming"),
        ]

    def start(self):
        bus.subscribe(EnvTopics.RAW_WINDOW_INFO, self._on_window_info)
        self.logger.info("Activity Classifier started")

    def stop(self):
        bus.unsubscribe(EnvTopics.RAW_WINDOW_INFO, self._on_window_info)
        self.logger.info("Activity Classifier stopped")

    def _on_window_info(self, event: Event):
        data = event.payload
        if data.get("tab_switch"): # Ignore partial updates
            return
            
        title = data.get("title", "").lower()
        app = data.get("app", "").lower()
        haystack = f"{title} {app}"
        
        scores: Dict[str, float] = {}
        
        for keywords, weight, label in self.rules:
            # Count how many keywords are present
            hits = sum(1 for kw in keywords if kw in haystack)
            if hits > 0:
                # Basic scoring: weight * (number of hits / total keywords) + bonus for app match
                score = weight * (hits / len(keywords)) * 2.0
                if any(kw in app for kw in keywords):
                    score += 0.3  # App match is a strong signal
                
                scores[label] = scores.get(label, 0.0) + score

        if not scores:
            bus.publish(EnvTopics.ACTIVITY_CLASSIFIED, {"name": "unknown", "confidence": 0.0, "reason": "No rules matched"})
            return

        # Get best match
        best_label = max(scores, key=scores.__getitem__)
        confidence = min(scores[best_label], 1.0)
        
        bus.publish(EnvTopics.ACTIVITY_CLASSIFIED, {
            "name": best_label,
            "confidence": confidence,
            "reason": f"Matched keywords for {best_label}"
        })
