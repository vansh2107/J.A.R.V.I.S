import os
import time
import shutil
import logging
from datetime import datetime
from typing import List, Optional

class ScreenshotMemory:
    """
    Manages screenshot storage with cleanup policies and retention limits.
    """
    
    def __init__(self, base_dir: str = "screenshots", max_files: int = 50, retention_days: int = 2):
        self.base_dir = base_dir
        self.max_files = max_files
        self.retention_days = retention_days
        
        if not os.path.exists(self.base_dir):
            os.makedirs(self.base_dir)

    def save_snapshot(self, b64_data: str, label: str = "auto") -> str:
        """Saves a base64 screenshot to disk and returns the path."""
        import base64
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"snap_{timestamp}_{label}.jpg"
        path = os.path.join(self.base_dir, filename)
        
        try:
            with open(path, "wb") as f:
                f.write(base64.b64decode(b64_data))
            
            self._cleanup()
            return path
        except Exception as e:
            logging.error(f"Vision Memory: Save failed: {e}")
            return ""

    def _cleanup(self):
        """Removes old files based on count and date."""
        try:
            files = [os.path.join(self.base_dir, f) for f in os.listdir(self.base_dir)]
            files.sort(key=os.path.getmtime, reverse=True)
            
            # Count-based cleanup
            if len(files) > self.max_files:
                for f in files[self.max_files:]:
                    os.remove(f)
                    
            # Date-based cleanup
            now = time.time()
            for f in files:
                if now - os.path.getmtime(f) > (self.retention_days * 86400):
                    if os.path.exists(f):
                        os.remove(f)
        except Exception as e:
            logging.debug(f"Vision Memory: Cleanup error: {e}")

    def get_latest_snapshots(self, count: int = 5) -> List[str]:
        """Returns paths to the most recent snapshots."""
        files = [os.path.join(self.base_dir, f) for f in os.listdir(self.base_dir)]
        files.sort(key=os.path.getmtime, reverse=True)
        return files[:count]
