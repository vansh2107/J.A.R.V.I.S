"""
Screen capture module.
Captures live screenshots and converts them to base64 for vision AI.
Always draws the current mouse cursor position as a bright crosshair
so the AI knows exactly where the pointer is.
"""

import base64
import io
from typing import Optional

import mss
import mss.tools
import pyautogui
from PIL import Image, ImageDraw, ImageFont


def _draw_cursor(draw: ImageDraw.Draw, cx: int, cy: int, scale: float = 1.0):
    """
    Draw a bright crosshair + circle at the cursor position (scaled coords).
    Makes the cursor clearly visible to the AI.
    """
    sx = int(cx * scale)
    sy = int(cy * scale)
    r  = 10   # circle radius
    arm = 18  # crosshair arm length
    w  = 2    # line width

    # Outer white ring for contrast on any background
    draw.ellipse([(sx - r - 1, sy - r - 1), (sx + r + 1, sy + r + 1)],
                 outline=(255, 255, 255), width=w + 1)
    # Inner bright cyan circle
    draw.ellipse([(sx - r, sy - r), (sx + r, sy + r)],
                 outline=(0, 220, 255), width=w)

    # Crosshair arms
    for dx, dy in [(-arm, 0), (arm, 0), (0, -arm), (0, arm)]:
        ex, ey = sx + dx, sy + dy
        # White shadow
        draw.line([(sx, sy), (ex + (1 if dx else 0), ey + (1 if dy else 0))],
                  fill=(255, 255, 255), width=w + 1)
        # Cyan line
        draw.line([(sx, sy), (ex, ey)], fill=(0, 220, 255), width=w)

    # Tiny dot at exact centre
    draw.ellipse([(sx - 2, sy - 2), (sx + 2, sy + 2)], fill=(255, 50, 50))


class ScreenCapture:
    def __init__(self):
        self._sct = mss.mss()
        self._actual_width = 0
        self._actual_height = 0

    def capture(self, monitor_index: Optional[int] = None, save_path: Optional[str] = None) -> Image.Image:
        """
        Capture the current screen as a PIL Image.
        If monitor_index is None, captures the primary monitor (index 1).
        If monitor_index is 0, captures all monitors (the whole virtual screen).
        """
        idx = monitor_index if monitor_index is not None else 1
        if idx >= len(self._sct.monitors):
            idx = 1 # Fallback to primary
            
        monitor = self._sct.monitors[idx]
        screenshot = self._sct.grab(monitor)
        img = Image.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")
        self._actual_width = img.width
        self._actual_height = img.height
        if save_path:
            img.save(save_path)
        return img

    def capture_to_base64(self, monitor_index: Optional[int] = None) -> str:
        """
        Capture screen with cursor overlay, return as base64 JPEG.
        Resizes to max 1280px wide for faster API transmission.
        """
        img = self.capture(monitor_index)
        
        max_width = 1280
        scale = 1.0
        if img.width > max_width:
            scale = max_width / img.width
            img = img.resize((max_width, int(img.height * scale)), Image.LANCZOS)

        # Draw cursor
        try:
            mx, my = pyautogui.position()
            # If we are capturing a specific monitor, we must offset the cursor position
            # mss monitor dict has 'left' and 'top'
            idx = monitor_index if monitor_index is not None else 1
            monitor = self._sct.monitors[idx]
            
            rel_mx = mx - monitor["left"]
            rel_my = my - monitor["top"]
            
            draw = ImageDraw.Draw(img)
            _draw_cursor(draw, rel_mx, rel_my, scale)
        except Exception:
            pass

        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=85)
        buffer.seek(0)
        return base64.b64encode(buffer.read()).decode("utf-8")

    def capture_with_grid(self, monitor_index: Optional[int] = None, grid_size: int = 50) -> tuple[str, int, int]:
        """
        Capture screen with coordinate grid AND cursor overlay.
        """
        img = self.capture(monitor_index)
        actual_w, actual_h = img.width, img.height

        max_width = 1280
        scale = 1.0
        if img.width > max_width:
            scale = max_width / img.width
            img = img.resize((max_width, int(img.height * scale)), Image.LANCZOS)

        draw = ImageDraw.Draw(img)
        w, h = img.size

        # Grid logic
        scaled_grid = max(10, int(grid_size * scale))
        try:
            label_font = ImageFont.truetype("arial.ttf", 11)
        except Exception:
            label_font = ImageFont.load_default()

        for x in range(0, w, scaled_grid):
            actual_x = int(x / scale)
            is_major = (actual_x % 200 == 0)
            draw.line([(x, 0), (x, h)], fill=(255, 50, 50) if is_major else (200, 0, 0), width=2 if is_major else 1)
            if is_major or actual_x % 100 == 0:
                draw.text((x + 2, 3), str(actual_x), fill=(0, 0, 0), font=label_font)
                draw.text((x + 1, 2), str(actual_x), fill=(255, 255, 80), font=label_font)

        for y in range(0, h, scaled_grid):
            actual_y = int(y / scale)
            is_major = (actual_y % 200 == 0)
            draw.line([(0, y), (w, y)], fill=(255, 50, 50) if is_major else (200, 0, 0), width=2 if is_major else 1)
            if is_major or actual_y % 100 == 0:
                draw.text((3, y + 2), str(actual_y), fill=(0, 0, 0), font=label_font)
                draw.text((2, y + 1), str(actual_y), fill=(255, 255, 80), font=label_font)

        # Cursor
        try:
            mx, my = pyautogui.position()
            idx = monitor_index if monitor_index is not None else 1
            monitor = self._sct.monitors[idx]
            rel_mx = mx - monitor["left"]
            rel_my = my - monitor["top"]
            
            _draw_cursor(draw, rel_mx, rel_my, scale)
            cx_scaled = int(rel_mx * scale)
            cy_scaled = int(rel_my * scale)
            cursor_label = f"CURSOR({mx},{my})"
            draw.text((cx_scaled + 14, cy_scaled - 14), cursor_label, fill=(0, 0, 0), font=label_font)
            draw.text((cx_scaled + 13, cy_scaled - 15), cursor_label, fill=(0, 255, 255), font=label_font)
        except Exception:
            pass

        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=88)
        buffer.seek(0)
        return base64.b64encode(buffer.read()).decode("utf-8"), actual_w, actual_h

    def close(self):
        self._sct.close()
