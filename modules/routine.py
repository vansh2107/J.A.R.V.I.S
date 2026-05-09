import logging
import os
import json
import time
from datetime import datetime
from typing import Dict, Any, List, Optional

class RoutineEngine:
    """Manages multi-step command sequences."""
    ROUTINES_FILE = "logs/routines.json"

    def __init__(self):
        self.routines: Dict[str, dict] = {}
        self._load()

    def _load(self):
        if os.path.exists(self.ROUTINES_FILE):
            try:
                with open(self.ROUTINES_FILE, "r", encoding="utf-8") as f:
                    self.routines = json.load(f)
            except: self.routines = {}
        else: self.routines = {}

    def _save(self):
        try:
            with open(self.ROUTINES_FILE, "w", encoding="utf-8") as f:
                json.dump(self.routines, f, indent=2)
        except: pass

    def create(self, name: str, steps: list) -> bool:
        key = name.lower().strip()
        self.routines[key] = {
            "name": key,
            "display_name": name.title(),
            "steps": steps,
            "created": datetime.now().isoformat()
        }
        self._save()
        return True

    def get(self, name: str) -> Optional[dict]:
        return self.routines.get(name.lower().strip())

    def list_all(self) -> List[str]:
        return [r["display_name"] for r in self.routines.values()]
