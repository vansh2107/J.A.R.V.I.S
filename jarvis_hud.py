import threading
import time
import math
from datetime import datetime

try:
    import tkinter as tk
    TKINTER_AVAILABLE = True
except ImportError:
    TKINTER_AVAILABLE = False


class JarvisHUD:
    def __init__(self):
        self.root = None
        self.canvas = None

        self.query = ""
        self.platforms = []
        self.answer = ""
        self.progress = 0
        self.status = "INITIALIZING"
        self.status_color = "#00c8ff"

        self._ready = threading.Event()
        self._closed = threading.Event()

        self.width = 720
        self.height = 720
        self.cx = self.width // 2
        self.cy = self.height // 2

        # Color palette — Iron Man arc reactor
        self.bg_color = "#020b14"
        self.cyan = "#00d4ff"
        self.cyan_dim = "#004466"
        self.gold = "#ffaa00"
        self.gold_dim = "#553300"
        self.white = "#e8f4ff"
        self.green = "#00ff99"
        self.red = "#ff3355"

        # Animation state
        self.rotation = 0
        self.pulse = 0
        self.scan_angle = 0
        self.ring_spin = [0, 0, 0]  # three ring layers
        self.tick = 0

        # Dragging
        self._drag_data = {"x": 0, "y": 0}
        self._animation_id = None

        self.max_answer_chars = 280

    # ─────────────────────────────────────────────
    #  PUBLIC API
    # ─────────────────────────────────────────────
    def show(self, query="", platforms=None):
        if not TKINTER_AVAILABLE:
            return
        if platforms is None:
            platforms = []
        self.query = query
        self.platforms = platforms
        self._closed.clear()
        self._thread = threading.Thread(target=self._run_tk, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def update_status(self, status, color=None):
        self.status = status
        if color:
            self.status_color = color

    def update_platforms(self, platforms):
        self.platforms = platforms

    def update_answer(self, answer):
        self.answer = answer

    def set_progress(self, progress):
        self.progress = max(0, min(100, progress))

    def close(self, delay=0):
        if not TKINTER_AVAILABLE:
            return
        if delay > 0:
            threading.Timer(delay, lambda: self.close(0)).start()
            return
        self._closed.set()

    # ─────────────────────────────────────────────
    #  TKINTER BOOTSTRAP
    # ─────────────────────────────────────────────
    def _run_tk(self):
        try:
            self.root = tk.Tk()
            self.root.overrideredirect(True)
            self.root.attributes("-topmost", True)
            self.root.attributes("-alpha", 0.96)
            self.root.configure(bg=self.bg_color)

            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            x = (sw - self.width) // 2
            y = (sh - self.height) // 2
            self.root.geometry(f"{self.width}x{self.height}+{x}+{y}")

            self.canvas = tk.Canvas(
                self.root, width=self.width, height=self.height,
                bg=self.bg_color, highlightthickness=0
            )
            self.canvas.pack(fill="both", expand=True)

            self.root.bind("<Escape>", lambda e: self.close())
            self.canvas.bind("<ButtonPress-1>", self._on_drag_start)
            self.canvas.bind("<B1-Motion>", self._on_drag_motion)

            self._ready.set()
            self._animate()
            self.root.mainloop()
        except Exception:
            pass
        finally:
            self._closed.set()
            self._ready.set()

    def _on_drag_start(self, event):
        self._drag_data["x"] = event.x
        self._drag_data["y"] = event.y

    def _on_drag_motion(self, event):
        try:
            x = self.root.winfo_x() - self._drag_data["x"] + event.x
            y = self.root.winfo_y() - self._drag_data["y"] + event.y
            self.root.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass

    # ─────────────────────────────────────────────
    #  DRAWING HELPERS
    # ─────────────────────────────────────────────
    def _arc(self, cx, cy, r, start, extent, color, width=2, style=tk.ARC):
        x0, y0 = cx - r, cy - r
        x1, y1 = cx + r, cy + r
        self.canvas.create_arc(
            x0, y0, x1, y1,
            start=start, extent=extent,
            outline=color, width=width, style=style
        )

    def _dot_ring(self, cx, cy, radius, n, color, size=2, offset_angle=0):
        """Place n dots evenly around a circle."""
        for i in range(n):
            angle = math.radians(offset_angle + i * 360 / n)
            x = cx + radius * math.cos(angle)
            y = cy - radius * math.sin(angle)
            self.canvas.create_oval(
                x - size, y - size, x + size, y + size,
                fill=color, outline=""
            )

    def _tick_ring(self, cx, cy, r_inner, r_outer, n, color, width=1, offset=0):
        """Radial tick marks around a circle."""
        for i in range(n):
            angle = math.radians(offset + i * 360 / n)
            x0 = cx + r_inner * math.cos(angle)
            y0 = cy - r_inner * math.sin(angle)
            x1 = cx + r_outer * math.cos(angle)
            y1 = cy - r_outer * math.sin(angle)
            self.canvas.create_line(x0, y0, x1, y1, fill=color, width=width)

    def _radial_line(self, cx, cy, r, angle_deg, color, width=1):
        angle = math.radians(angle_deg)
        x = cx + r * math.cos(angle)
        y = cy - r * math.sin(angle)
        self.canvas.create_line(cx, cy, x, y, fill=color, width=width)

    def _spoke_indicator(self, cx, cy, r, angle_deg, length, color, width=2):
        """A line segment on the circumference, like a clock hand tip."""
        a = math.radians(angle_deg)
        x1 = cx + r * math.cos(a)
        y1 = cy - r * math.sin(a)
        x2 = cx + (r + length) * math.cos(a)
        y2 = cy - (r + length) * math.sin(a)
        self.canvas.create_line(x1, y1, x2, y2, fill=color, width=width)

    # ─────────────────────────────────────────────
    #  MAIN ANIMATION LOOP
    # ─────────────────────────────────────────────
    def _animate(self):
        if not self.root:
            return

        if self._closed.is_set():
            try:
                if self._animation_id:
                    self.root.after_cancel(self._animation_id)
                self.root.quit()
                self.root.destroy()
            except Exception:
                pass
            finally:
                self.root = None
            return

        try:
            self.canvas.delete("all")
            self.tick += 1

            # Update animation state
            self.rotation = (self.rotation + 0.8) % 360
            self.scan_angle = (self.scan_angle + 1.2) % 360
            self.ring_spin[0] = (self.ring_spin[0] + 0.5) % 360
            self.ring_spin[1] = (self.ring_spin[1] - 0.3) % 360
            self.ring_spin[2] = (self.ring_spin[2] + 0.15) % 360
            self.pulse = 0.5 + 0.5 * math.sin(self.tick * 0.08)

            self._draw_frame()

            self._animation_id = self.root.after(33, self._animate)  # ~30fps
        except tk.TclError:
            pass

    # ─────────────────────────────────────────────
    #  FULL FRAME DRAW
    # ─────────────────────────────────────────────
    def _draw_frame(self):
        cx, cy = self.cx, self.cy

        # ── Corner brackets ──────────────────────
        self._draw_corner_brackets()

        # ── Outermost holo ring (290) ─────────────
        # Segmented arc: broken ring
        for i in range(12):
            start = self.ring_spin[2] + i * 30
            self._arc(cx, cy, 290, start, 22, self.cyan_dim, width=1)

        # ── Tech data ring (270) — rotating dashes ─
        self._tick_ring(cx, cy, 265, 275, 72, self.cyan_dim, width=1, offset=self.ring_spin[0])

        # ── Outer solid ring (250) ────────────────
        self._arc(cx, cy, 250, 0, 359, self.cyan, width=2)

        # ── Gold arc progress ring (240) ──────────
        progress_extent = (self.progress / 100) * 359
        self._arc(cx, cy, 240, 90, -progress_extent, self.gold, width=4)
        # Opposite dim arc
        if progress_extent < 359:
            self._arc(cx, cy, 240, 90 - progress_extent, -(359 - progress_extent), self.gold_dim, width=1)

        # Progress tip indicator
        tip_angle = 90 - progress_extent
        self._spoke_indicator(cx, cy, 235, tip_angle, 14, self.gold, width=3)

        # ── Tick marks on ring 250 ────────────────
        self._tick_ring(cx, cy, 243, 257, 60, self.cyan_dim, width=1, offset=self.ring_spin[1])
        # Major ticks every 30°
        self._tick_ring(cx, cy, 238, 258, 12, self.cyan, width=2, offset=self.ring_spin[1])

        # ── Rotating scanner sweep (210) ─────────
        # Faint filled wedge effect — draw a few arcs with decreasing alpha
        for i in range(6):
            col = self._fade(self.cyan, 0.15 - i * 0.02)
            self._arc(cx, cy, 210, self.scan_angle - i * 3, 3, col, width=8)

        # ── Mid ring (210) ────────────────────────
        self._arc(cx, cy, 210, 0, 359, self.cyan_dim, width=1)

        # Dot ring
        self._dot_ring(cx, cy, 225, 48, self.cyan_dim, size=1.5, offset_angle=self.ring_spin[0])
        self._dot_ring(cx, cy, 225, 6, self.cyan, size=3, offset_angle=self.ring_spin[0])

        # ── Rotating bracket arms (190) ──────────
        for i in range(4):
            a = self.ring_spin[0] + i * 90
            self._arc(cx, cy, 190, a, 25, self.cyan, width=3)
            self._arc(cx, cy, 190, a + 45, 5, self.gold, width=3)

        # ── Inner data ring (170) ─────────────────
        self._arc(cx, cy, 170, 0, 359, self.cyan, width=1)
        self._tick_ring(cx, cy, 165, 175, 36, self.cyan_dim, width=1, offset=self.ring_spin[1] * 2)

        # ── Counter-rotating inner brackets (155) ─
        for i in range(3):
            a = self.ring_spin[1] + i * 120
            self._arc(cx, cy, 155, a, 35, self.cyan, width=2)

        # ── Spinning hex-like segments (130) ──────
        for i in range(6):
            a = self.ring_spin[0] * 2 + i * 60
            self._arc(cx, cy, 130, a, 18, self.cyan, width=3)
        for i in range(6):
            a = self.ring_spin[0] * 2 + i * 60 + 30
            self._arc(cx, cy, 130, a, 8, self.gold, width=2)

        # ── Core glow rings ───────────────────────
        glow_r = int(90 + self.pulse * 6)
        pulse_col = self._lerp_color("#003344", "#00c8ff", self.pulse * 0.4)
        self._arc(cx, cy, glow_r, 0, 359, pulse_col, width=int(8 + self.pulse * 4))
        self._arc(cx, cy, 85, 0, 359, self.cyan, width=2)

        # Inner dot ring on core
        self._dot_ring(cx, cy, 75, 24, self.cyan_dim, size=1.5, offset_angle=self.ring_spin[2] * 3)
        self._dot_ring(cx, cy, 75, 4, self.cyan, size=3, offset_angle=self.ring_spin[2] * 3)

        # ── Arc reactor center ────────────────────
        # Pulsing filled center circle
        center_r = int(58 + self.pulse * 4)
        self.canvas.create_oval(
            cx - center_r, cy - center_r, cx + center_r, cy + center_r,
            fill="#001a2e", outline=self.cyan, width=2
        )
        # Inner bright core
        core_r = int(32 + self.pulse * 5)
        core_col = self._lerp_color("#003355", "#00d4ff", self.pulse)
        self.canvas.create_oval(
            cx - core_r, cy - core_r, cx + core_r, cy + core_r,
            fill=core_col, outline=""
        )
        # Bright center dot
        self.canvas.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, fill="white", outline="")

        # ── Text overlay ──────────────────────────
        self._draw_text_overlay()

    def _draw_corner_brackets(self):
        c = self.cyan
        m = 12
        L = 40
        th = 2
        W, H = self.width, self.height
        coords = [
            # TL
            [(m, m + L, m, m), (m, m, m + L, m)],
            # TR
            [(W - m - L, m, W - m, m), (W - m, m, W - m, m + L)],
            # BL
            [(m, H - m - L, m, H - m), (m, H - m, m + L, H - m)],
            # BR
            [(W - m - L, H - m, W - m, H - m), (W - m, H - m, W - m, H - m - L)],
        ]
        for pair in coords:
            for seg in pair:
                self.canvas.create_line(*seg, fill=c, width=th)

        # Corner accent dots
        offsets = [(m, m), (W - m, m), (m, H - m), (W - m, H - m)]
        for ox, oy in offsets:
            self.canvas.create_oval(ox - 3, oy - 3, ox + 3, oy + 3, fill=self.gold, outline="")

    def _draw_text_overlay(self):
        cx, cy = self.cx, self.cy
        ts = datetime.now().strftime("%H:%M:%S")

        # Header
        self.canvas.create_text(
            22, 18, text="J.A.R.V.I.S.", fill=self.cyan,
            font=("Courier", 15, "bold"), anchor="nw"
        )
        self.canvas.create_text(
            self.width - 22, 18, text=ts, fill=self.cyan,
            font=("Courier", 11), anchor="ne"
        )

        # Status badge — top right inner
        scol = self.status_color
        self.canvas.create_rectangle(
            self.width - 160, 40, self.width - 22, 62,
            outline=scol, width=1, fill="#010810"
        )
        self.canvas.create_text(
            self.width - 91, 51, text=f"● {self.status}",
            fill=scol, font=("Courier", 9, "bold")
        )

        # Progress % — bottom left
        self.canvas.create_text(
            22, self.height - 18,
            text=f"PROGRESS: {self.progress}%",
            fill=self.gold, font=("Courier", 9, "bold"), anchor="sw"
        )

        # System label bottom right
        self.canvas.create_text(
            self.width - 22, self.height - 18,
            text="STARK TECH v4.2",
            fill=self.cyan_dim, font=("Courier", 8), anchor="se"
        )

        # Query text — upper-left quadrant area (outside ring)
        query_display = self.query[:55] + ("…" if len(self.query) > 55 else "")
        self.canvas.create_text(
            22, 72, text="▸ QUERY", fill=self.cyan,
            font=("Courier", 8, "bold"), anchor="nw"
        )
        self.canvas.create_text(
            22, 88, text=query_display, fill=self.white,
            font=("Courier", 9), anchor="nw", width=200
        )

        # Platforms — lower-left quadrant
        if self.platforms:
            self.canvas.create_text(
                22, self.height - 65,
                text="▸ TARGETS", fill=self.cyan,
                font=("Courier", 8, "bold"), anchor="nw"
            )
            pt = " | ".join(self.platforms)[:40]
            self.canvas.create_text(
                22, self.height - 50,
                text=pt, fill=self.gold,
                font=("Courier", 9), anchor="nw"
            )

        # Analysis text — right side panel
        self.canvas.create_text(
            self.width - 22, 72,
            text="▸ ANALYSIS", fill=self.cyan,
            font=("Courier", 8, "bold"), anchor="ne"
        )
        display_answer = self.answer
        if len(display_answer) > self.max_answer_chars:
            display_answer = "…" + display_answer[-self.max_answer_chars:]
        cursor = "█" if int(time.time() * 2) % 2 == 0 else " "
        self.canvas.create_text(
            self.width - 22, 90,
            text=display_answer + cursor,
            fill="#88ccff", font=("Courier", 9),
            anchor="ne", width=190, justify="right"
        )

    # ─────────────────────────────────────────────
    #  COLOR UTILITIES
    # ─────────────────────────────────────────────
    def _fade(self, hex_color, alpha):
        """Blend hex_color toward bg at given alpha (0–1)."""
        return self._lerp_color(self.bg_color, hex_color, alpha)

    @staticmethod
    def _lerp_color(c1, c2, t):
        """Linear interpolate between two hex colors."""
        t = max(0.0, min(1.0, t))
        r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
        r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        return f"#{r:02x}{g:02x}{b:02x}"


# ─────────────────────────────────────────────────
#  Quick demo — run directly
# ─────────────────────────────────────────────────
if __name__ == "__main__":
    hud = JarvisHUD()
    hud.show(query="Analyzing arc reactor output levels", platforms=["REPULSOR", "MARK-VII"])
    hud.update_status("ONLINE", "#00ff99")

    steps = [
        (1.0, 10, "Initializing subsystems..."),
        (1.5, 30, "Running diagnostics on power core..."),
        (1.5, 55, "Cross-referencing Stark database..."),
        (1.5, 75, "Calculating optimal flight trajectory..."),
        (1.5, 90, "All systems nominal. Ready for deployment."),
        (2.0, 100, "Suit integrity: 100%. Arc reactor: STABLE."),
    ]

    def run_demo():
        time.sleep(0.5)
        for delay, prog, msg in steps:
            time.sleep(delay)
            hud.set_progress(prog)
            hud.update_answer(msg)

        hud.update_status("MISSION COMPLETE", "#00ff99")
        time.sleep(3)
        hud.close()

    t = threading.Thread(target=run_demo, daemon=True)
    t.start()

    import time as _time
    while not hud._closed.is_set():
        _time.sleep(0.1)