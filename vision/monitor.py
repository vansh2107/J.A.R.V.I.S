"""
Continuous screen monitor.
Captures a screenshot every second in a background thread.
Any part of the system can call get_latest() to get the most recent frame
without triggering a new capture.
"""

import logging
import threading
import time
from typing import Optional

from vision.screen import ScreenCapture

log = logging.getLogger(__name__)


class ScreenMonitor:
    """
    Background thread that captures the screen every `interval` seconds.
    Provides the latest screenshot to whoever needs it instantly.
    """

    def __init__(self, interval: float = 1.0):
        self.interval = interval
        self._screen = ScreenCapture()
        self._latest_b64: Optional[str] = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._capture_count = 0
        self._last_error_log: float = 0.0

    def start(self):
        """Start the background capture loop."""
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="ScreenMonitor")
        self._thread.start()

    def stop(self):
        """Stop the background capture loop."""
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _loop(self):
        # Create a fresh mss instance inside this thread — mss is not thread-safe
        import mss as _mss
        import pyautogui
        from PIL import Image, ImageDraw

        with _mss.mss() as sct:
            while not self._stop.is_set():
                try:
                    monitor = sct.monitors[1]
                    screenshot = sct.grab(monitor)
                    img = Image.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")

                    # Resize
                    max_width = 1280
                    scale = 1.0
                    if img.width > max_width:
                        scale = max_width / img.width
                        img = img.resize((max_width, int(img.height * scale)), Image.LANCZOS)

                    # Draw cursor crosshair. Screen pixel coordinates are
                    # relative to the monitor origin; the vision prompt uses
                    # absolute physical coordinates, but the drawn overlay must
                    # be positioned within the captured frame (monitor.left/top
                    # offset for multi-monitor setups).
                    try:
                        from vision.screen import _draw_cursor
                        mx, my = pyautogui.position()
                        rel_x = mx - monitor.get("left", 0)
                        rel_y = my - monitor.get("top", 0)
                        draw = ImageDraw.Draw(img)
                        _draw_cursor(draw, rel_x, rel_y, scale)
                    except Exception as exc:
                        self._log_error_throttled("cursor overlay", exc)

                    import base64
                    import io
                    buf = io.BytesIO()
                    img.save(buf, format="JPEG", quality=85)
                    buf.seek(0)
                    b64 = base64.b64encode(buf.read()).decode("utf-8")

                    with self._lock:
                        self._latest_b64 = b64
                        self._capture_count += 1
                        cap = self._capture_count
                    if cap % 20 == 0:
                        try:
                            from core.ecosystem_events import Subsystem
                            from event_bus import EventPriority, bus

                            bus.publish(
                                "screen_context_changed",
                                {"capture_count": cap},
                                priority=EventPriority.BACKGROUND,
                                source="vision.monitor",
                                subsystem=Subsystem.VISION.value,
                            )
                        except Exception:
                            log.debug("screen_context_changed publish failed", exc_info=True)
                except Exception as exc:
                    # The monitor must survive transient capture errors, but
                    # don't hide them completely.
                    self._log_error_throttled("screen capture", exc)
                time.sleep(self.interval)

    def _log_error_throttled(self, what: str, exc: Exception) -> None:
        """Log a monitor warning at most once every 30 seconds."""
        now = time.time()
        if now - self._last_error_log >= 30.0:
            self._last_error_log = now
            log.warning("ScreenMonitor: %s failed: %s", what, exc)

    def get_latest(self) -> Optional[str]:
        """
        Return the most recently captured screenshot as base64.
        Returns None if no capture has happened yet.
        """
        with self._lock:
            return self._latest_b64

    def get_latest_with_grid(self) -> tuple[Optional[str], int, int]:
        """
        Capture a FRESH screenshot with coordinate grid for precise clicking.
        Always does a live capture (not cached) so cursor position is current.

        Grid: 50px intervals, high-contrast yellow labels with black shadow,
        major lines every 200px. Cursor position labelled explicitly.
        """
        import base64
        import io

        import mss as _mss
        import pyautogui
        from PIL import Image, ImageDraw, ImageFont

        from vision.screen import _draw_cursor

        with _mss.mss() as sct:
            monitor = sct.monitors[1]
            screenshot = sct.grab(monitor)
            img = Image.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")

        actual_w, actual_h = img.width, img.height
        max_width = 1280
        scale = 1.0
        if img.width > max_width:
            scale = max_width / img.width
            img = img.resize((max_width, int(img.height * scale)), Image.LANCZOS)

        draw = ImageDraw.Draw(img)
        w, h = img.size

        # Denser 50px grid
        grid_size = 50
        scaled_grid = max(10, int(grid_size * scale))

        try:
            label_font = ImageFont.truetype("arial.ttf", 11)
        except Exception:
            label_font = ImageFont.load_default()

        for x in range(0, w, scaled_grid):
            actual_x = int(x / scale)
            is_major = (actual_x % 200 == 0)
            draw.line([(x, 0), (x, h)],
                      fill=(255, 50, 50) if is_major else (200, 0, 0),
                      width=2 if is_major else 1)
            if is_major or actual_x % 100 == 0:
                draw.text((x + 2, 3), str(actual_x), fill=(0, 0, 0), font=label_font)
                draw.text((x + 1, 2), str(actual_x), fill=(255, 255, 80), font=label_font)

        for y in range(0, h, scaled_grid):
            actual_y = int(y / scale)
            is_major = (actual_y % 200 == 0)
            draw.line([(0, y), (w, y)],
                      fill=(255, 50, 50) if is_major else (200, 0, 0),
                      width=2 if is_major else 1)
            if is_major or actual_y % 100 == 0:
                draw.text((3, y + 2), str(actual_y), fill=(0, 0, 0), font=label_font)
                draw.text((2, y + 1), str(actual_y), fill=(255, 255, 80), font=label_font)

        # Cursor overlay + explicit coordinate label
        try:
            mx, my = pyautogui.position()
            rel_x = mx - monitor.get("left", 0)
            rel_y = my - monitor.get("top", 0)
            _draw_cursor(draw, rel_x, rel_y, scale)
            cx_scaled = int(rel_x * scale)
            cy_scaled = int(rel_y * scale)
            cursor_label = f"CURSOR({mx},{my})"
            draw.text((cx_scaled + 14, cy_scaled - 14), cursor_label,
                      fill=(0, 0, 0), font=label_font)
            draw.text((cx_scaled + 13, cy_scaled - 15), cursor_label,
                      fill=(0, 255, 255), font=label_font)
        except Exception as exc:
            self._log_error_throttled("grid cursor overlay", exc)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=88)
        buf.seek(0)
        return base64.b64encode(buf.read()).decode("utf-8"), actual_w, actual_h

    def clear_latest(self) -> None:
        """Drop the cached frame (used when stopping so restarts never see stale pixels)."""
        with self._lock:
            self._latest_b64 = None

    def capture_fresh(self) -> Optional[str]:
        """Perform a live capture now, update the cache, and return the frame.

        The background monitor can be up to one interval stale, which is
        inaccurate right after our own actions (e.g. opening an app or typing).
        Callers that need current pixels should use this instead of
        ``get_latest()``. Returns None only if the live capture fails.
        """
        try:
            b64 = self._screen.capture_to_base64()
        except Exception as exc:
            self._log_error_throttled("fresh capture", exc)
            return None
        if b64:
            with self._lock:
                self._latest_b64 = b64
                self._capture_count += 1
        return b64

    def wait_for_first_capture(self, timeout: float = 5.0) -> bool:
        """Block until at least one screenshot has been captured."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self._lock:
                if self._latest_b64 is not None:
                    return True
            time.sleep(0.1)
        return False

    @property
    def capture_count(self) -> int:
        with self._lock:
            return self._capture_count

    def close(self):
        self.stop()
        self._screen.close()
