"""
jarvis_hud.py — Persistent always-on JARVIS HUD widget.

Behaviour:
  • Anchored bottom-right, always-on-top, no taskbar entry, no title bar.
  • Idle state  : 380 × 220 px — arc reactor animation + clock + command input.
  • Active state: 380 × 420 px — expands to show query / platforms / answer.
  • close()       → collapses back to idle after 5 s (does NOT destroy window).
  • force_close() → actually destroys the window.
  • set_command_callback(fn) → fn(text) called when user presses Enter.
"""

import json
import threading
import time
import math
from datetime import datetime

try:
    import tkinter as tk
    TKINTER_AVAILABLE = True
except ImportError:
    TKINTER_AVAILABLE = False

# ── Layout constants ──────────────────────────────────────────────────────────
_W          = 380          # fixed width
_H_IDLE     = 220          # collapsed height
_H_ACTIVE   = 420          # expanded height
_MARGIN     = 12           # gap from screen edge
_FPS        = 30
_FRAME_MS   = 1000 // _FPS
_EXPAND_MS  = 300          # height animation duration
_IDLE_DELAY = 5.0          # seconds before collapsing after close()

# Arc reactor geometry (scaled for 380 px width)
_CX         = _W // 2      # 190
_CY_IDLE    = 95           # reactor centre-y in idle state
_CY_ACTIVE  = 175          # reactor centre-y in active state
_R_OUTER    = 70           # outermost ring radius
_R_CORE     = 28           # core circle radius

_DRAG_HANDLE_H    = 30                  # height of the drag handle bar at top
_DRAG_HANDLE_FILE = "logs/hud_position.json" # persisted window position


class JarvisHUD:
    # ── Construction ─────────────────────────────────────────────────────────
    def __init__(self):
        self.root   = None
        self.canvas = None
        self._cmd_var    = None   # StringVar for command entry
        self._cmd_entry  = None   # Entry widget
        self._cmd_cb     = None   # callback(text) on Enter

        # Content
        self.query    = ""
        self.platforms = []
        self.answer   = ""
        self.progress = 0
        self.status   = "STANDBY"
        self.status_color = "#00d4ff"

        # State flags
        self._active      = False   # True = expanded
        self._force_closed = False
        self._idle_timer  = None    # threading.Timer for auto-collapse
        self._ready       = threading.Event()

        # Current window height (animated)
        self._cur_height  = _H_IDLE
        self._tgt_height  = _H_IDLE

        # Animation state
        self.rotation   = 0.0
        self.scan_angle = 0.0
        self.ring_spin  = [0.0, 0.0, 0.0]
        self.pulse      = 0.0
        self.tick       = 0
        self._anim_id   = None

        # Colours
        self.bg_color  = "#020b14"
        self.cyan      = "#00d4ff"
        self.cyan_dim  = "#004466"
        self.gold      = "#ffaa00"
        self.gold_dim  = "#553300"
        self.white     = "#e8f4ff"
        self.green     = "#00ff99"

        self.max_answer_chars = 200

        # Drag state
        self._drag_data = {
            "x":        0,      # cursor x at drag start (relative to window)
            "y":        0,      # cursor y at drag start (relative to window)
            "dragging": False,  # True while left button is held
        }

    # ── Public API ────────────────────────────────────────────────────────────

    def set_command_callback(self, fn):
        """Register fn(text) to be called when the user submits a command."""
        self._cmd_cb = fn

    def show_persistent(self):
        """Start the HUD window once. Call this at JARVIS startup."""
        if not TKINTER_AVAILABLE:
            return
        t = threading.Thread(target=self._run_tk, daemon=True)
        t.start()
        self._ready.wait(timeout=3.0)

    # Legacy compatibility — still works for one-shot queries
    def show(self, query="", platforms=None):
        self.activate(query=query, platforms=platforms or [])

    def activate(self, query="", platforms=None):
        """Expand the HUD and display a new query."""
        self.query     = query
        self.platforms = platforms or []
        self.answer    = ""
        self.progress  = 0
        self.status    = "SCANNING"
        self.status_color = "#ffaa00"
        self._cancel_idle_timer()
        self._set_active(True)

    def update_status(self, status, color=None):
        self.status = status
        if color:
            self.status_color = color

    def update_platforms(self, platforms):
        self.platforms = platforms

    def update_answer(self, answer):
        self.answer = answer

    def set_progress(self, progress):
        self.progress = max(0, min(100, int(progress)))

    def close(self, delay=0.0):
        """Collapse to idle after `delay` seconds. Does NOT destroy window."""
        if not TKINTER_AVAILABLE:
            return
        if delay > 0:
            self._cancel_idle_timer()
            self._idle_timer = threading.Timer(delay, self._collapse_to_idle)
            self._idle_timer.daemon = True
            self._idle_timer.start()
        else:
            self._collapse_to_idle()

    def hide_for_screenshot(self):
        """Temporarily hide the HUD window so it is excluded from screenshots.

        Must be called from any thread — schedules the withdraw on the Tk
        event loop via after() to avoid cross-thread Tk calls.
        Call restore_after_screenshot() after the capture is done.
        """
        if self.root:
            try:
                self.root.after(0, self.root.withdraw)
            except Exception:
                pass

    def restore_after_screenshot(self):
        """Restore the HUD window after a screenshot has been captured."""
        if self.root:
            try:
                self.root.after(0, self.root.deiconify)
            except Exception:
                pass

    def force_close(self):
        """Actually destroy the HUD window."""
        self._force_closed = True
        self._cancel_idle_timer()

    # ── Internal state helpers ────────────────────────────────────────────────

    def _collapse_to_idle(self):
        self.status       = "STANDBY"
        self.status_color = self.cyan
        self._set_active(False)

    def _set_active(self, active: bool):
        self._active     = active
        self._tgt_height = _H_ACTIVE if active else _H_IDLE

    def _cancel_idle_timer(self):
        if self._idle_timer:
            self._idle_timer.cancel()
            self._idle_timer = None

    # ── Tkinter bootstrap ─────────────────────────────────────────────────────

    def _run_tk(self):
        try:
            self.root = tk.Tk()
            self.root.overrideredirect(True)          # no title bar
            self.root.attributes("-topmost", True)
            self.root.attributes("-alpha", 0.92)
            self.root.attributes("-toolwindow", True) # no taskbar entry (Windows)
            self.root.configure(bg=self.bg_color)
            self.root.resizable(False, False)

            # ── Initial position: load saved or default to bottom-right ───────
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            total_h = _H_IDLE + 36
            try:
                with open(_DRAG_HANDLE_FILE) as f:
                    pos = json.load(f)
                x = int(pos["x"])
                y = int(pos["y"])
                # Clamp to current screen in case resolution changed
                x = max(0, min(x, sw - _W))
                y = max(0, min(y, sh - total_h))
            except Exception:
                # Default: bottom-right corner
                x = sw - _W - _MARGIN
                y = sh - total_h - _MARGIN

            self.root.geometry(f"{_W}x{total_h}+{x}+{y}")

            # Canvas fills the top portion; entry sits at the bottom
            self.canvas = tk.Canvas(
                self.root, width=_W, height=_H_IDLE,
                bg=self.bg_color, highlightthickness=0
            )
            self.canvas.pack(side="top", fill="x")

            self._build_command_input()

            # ── Drag bindings ─────────────────────────────────────────────────
            # Bind ONLY to canvas — drag is restricted to the top handle zone
            # inside _on_drag_start. Root binding caused accidental drags.
            for widget in (self.canvas,):
                widget.bind("<ButtonPress-1>",   self._on_drag_start)
                widget.bind("<B1-Motion>",        self._on_drag_motion)
                widget.bind("<ButtonRelease-1>",  self._on_drag_end)

            # Cursor changes on hover (canvas only — entry handles its own)
            self.canvas.bind("<Motion>", self._on_mouse_motion)

            # Entry must NOT trigger drag — block only the press event.
            # Motion and release events bubble up correctly without blocking.
            self._cmd_entry.bind("<ButtonPress-1>", lambda e: "break")

            self._ready.set()
            self._animate()
            self.root.mainloop()
        except Exception as e:
            import logging
            logging.debug(f"JarvisHUD _run_tk error: {e}")
        finally:
            self._ready.set()

    def _position_window(self, height):
        """Resize the window height while keeping the current X/Y position.

        Called during the expand/collapse animation. Does NOT move the window
        horizontally or vertically — the user may have dragged it elsewhere.
        """
        if not self.root:
            return
        try:
            x = self.root.winfo_x()
            y = self.root.winfo_y()
            total_h = height + 36   # canvas + entry bar
            # Clamp so the window doesn't go below the screen bottom
            sh = self.root.winfo_screenheight()
            y = min(y, sh - total_h)
            self.root.wm_geometry(f"{_W}x{total_h}+{x}+{y}")
        except tk.TclError:
            pass

    def _build_command_input(self):
        """Build the command entry bar at the bottom of the HUD."""
        bar = tk.Frame(self.root, bg="#010d1a", height=36)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)

        self._cmd_var = tk.StringVar()

        self._cmd_entry = tk.Entry(
            bar,
            textvariable=self._cmd_var,
            bg="#010d1a",
            fg=self.cyan,
            insertbackground=self.cyan,
            font=("Courier", 10),
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightcolor=self.cyan,
            highlightbackground="#003344",
        )
        self._cmd_entry.pack(fill="both", expand=True, padx=6, pady=6)

        # Placeholder
        self._set_placeholder()
        self._cmd_entry.bind("<FocusIn>",  self._on_entry_focus_in)
        self._cmd_entry.bind("<FocusOut>", self._on_entry_focus_out)
        self._cmd_entry.bind("<Return>",   self._on_entry_submit)

        # Give initial focus to the entry, but do NOT re-steal it on every
        # root FocusIn — that would cancel drag events mid-motion.
        self._cmd_entry.focus_set()

    _PLACEHOLDER = "ENTER COMMAND..."

    def _set_placeholder(self):
        self._cmd_var.set(self._PLACEHOLDER)
        self._cmd_entry.config(fg="#004466")

    def _on_entry_focus_in(self, _event):
        if self._cmd_var.get() == self._PLACEHOLDER:
            self._cmd_var.set("")
            self._cmd_entry.config(fg=self.cyan)

    def _on_entry_focus_out(self, _event):
        if not self._cmd_var.get().strip():
            self._set_placeholder()

    def _on_entry_submit(self, _event):
        text = self._cmd_var.get().strip()
        if text and text != self._PLACEHOLDER:
            self._cmd_var.set("")
            self._cmd_entry.config(fg=self.cyan)
            if self._cmd_cb:
                threading.Thread(
                    target=self._cmd_cb, args=(text,), daemon=True
                ).start()

    # ── Animation loop ────────────────────────────────────────────────────────

    def _animate(self):
        if not self.root:
            return

        # Force-close requested
        if self._force_closed:
            try:
                if self._anim_id:
                    self.root.after_cancel(self._anim_id)
                self.root.quit()
                self.root.destroy()
            except Exception:
                pass
            finally:
                self.root = None
            return

        try:
            # ── Height animation ──────────────────────────────────────────────
            if self._cur_height != self._tgt_height:
                step = (_H_ACTIVE - _H_IDLE) * (_FRAME_MS / _EXPAND_MS)
                if self._cur_height < self._tgt_height:
                    self._cur_height = min(self._tgt_height, self._cur_height + step)
                else:
                    self._cur_height = max(self._tgt_height, self._cur_height - step)
                h = int(self._cur_height)
                self.canvas.config(height=h)
                self._position_window(h)

            # ── Physics ───────────────────────────────────────────────────────
            self.tick       += 1
            self.rotation    = (self.rotation   + 0.8)  % 360
            self.scan_angle  = (self.scan_angle  + 1.2)  % 360
            self.ring_spin[0]= (self.ring_spin[0]+ 0.5)  % 360
            self.ring_spin[1]= (self.ring_spin[1]- 0.3)  % 360
            self.ring_spin[2]= (self.ring_spin[2]+ 0.15) % 360
            self.pulse       = 0.5 + 0.5 * math.sin(self.tick * 0.08)

            # ── Draw ──────────────────────────────────────────────────────────
            self.canvas.delete("all")
            self._draw_frame()

            self._anim_id = self.root.after(_FRAME_MS, self._animate)
        except tk.TclError:
            pass

    # ── Drag handle drawing ───────────────────────────────────────────────────

    def _draw_drag_handle(self):
        """Draw a subtle grab-bar at the very top of the canvas.

        Visual: dark bar + 3 short horizontal lines (≡) + tiny "⠿ DRAG" label.
        Functional: drag works on the entire window, not just this bar.
        """
        W = _W
        H = _DRAG_HANDLE_H

        # Background bar
        self.canvas.create_rectangle(
            0, 0, W, H,
            fill="#001a2e", outline=""
        )

        # Three grip lines, centred horizontally
        cx = W // 2
        for i, dy in enumerate((-5, 0, 5)):
            y = H // 2 + dy
            self.canvas.create_line(
                cx - 22, y, cx + 22, y,
                fill="#002233", width=2
            )

        # "⠿ DRAG" hint label
        self.canvas.create_text(
            W // 2, H // 2,
            text="⠿  DRAG",
            fill="#004466",
            font=("Courier", 7)
        )

    # ── Drag event handlers ───────────────────────────────────────────────────

    def _on_drag_start(self, event):
        """Start drag only when the click lands inside the drag handle bar."""
        if event.y > _DRAG_HANDLE_H:
            # Click is below the handle — do not drag
            self._drag_data["dragging"] = False
            return
        self._drag_data["x"]        = event.x_root
        self._drag_data["y"]        = event.y_root
        self._drag_data["dragging"] = True

    def _on_drag_motion(self, event):
        """Move the window by the delta since the last recorded position."""
        if not self._drag_data["dragging"]:
            return
        try:
            dx = event.x_root - self._drag_data["x"]
            dy = event.y_root - self._drag_data["y"]

            new_x = self.root.winfo_x() + dx
            new_y = self.root.winfo_y() + dy

            # Clamp to screen boundaries
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            total_h = int(self._cur_height) + 36
            new_x = max(0, min(new_x, sw - _W))
            new_y = max(0, min(new_y, sh - total_h))

            self.root.wm_geometry(f"+{new_x}+{new_y}")

            # Update reference point for next motion event
            self._drag_data["x"] = event.x_root
            self._drag_data["y"] = event.y_root
        except tk.TclError:
            pass

    def _on_drag_end(self, event):
        """Clear drag flag and persist the final window position."""
        self._drag_data["dragging"] = False
        try:
            pos = {"x": self.root.winfo_x(), "y": self.root.winfo_y()}
            with open(_DRAG_HANDLE_FILE, "w") as f:
                json.dump(pos, f)
        except Exception:
            pass

    def _on_mouse_motion(self, event):
        """Change cursor based on hover zone."""
        h = int(self._cur_height)
        if event.y <= _DRAG_HANDLE_H:
            self.canvas.config(cursor="fleur")   # grab cursor in drag zone
        elif event.y > h - 40:
            self.canvas.config(cursor="xterm")   # text cursor near input
        else:
            self.canvas.config(cursor="arrow")   # default arrow elsewhere

    # ── Drawing ───────────────────────────────────────────────────────────────

    def _draw_frame(self):
        h   = int(self._cur_height)
        # Reactor centre moves up/down with height
        t   = max(0.0, min(1.0, (h - _H_IDLE) / (_H_ACTIVE - _H_IDLE)))
        cy  = int(_CY_IDLE + (_CY_ACTIVE - _CY_IDLE) * t)
        cx  = _CX

        self._draw_drag_handle()
        self._draw_corner_brackets(h)
        self._draw_reactor(cx, cy)
        self._draw_text_overlay(cx, cy, h)

    def _draw_reactor(self, cx, cy):
        R = _R_OUTER

        # ── Segmented outer halo ──────────────────────────────────────────────
        for i in range(8):
            start = self.ring_spin[2] + i * 45
            self._arc(cx, cy, R + 14, start, 30, self.cyan_dim, width=1)

        # ── Outer solid ring ──────────────────────────────────────────────────
        self._arc(cx, cy, R, 0, 359, self.cyan, width=2)

        # ── Gold progress arc ─────────────────────────────────────────────────
        ext = (self.progress / 100) * 359
        self._arc(cx, cy, R - 8, 90, -ext, self.gold, width=3)
        if ext < 359:
            self._arc(cx, cy, R - 8, 90 - ext, -(359 - ext), self.gold_dim, width=1)
        # Tip indicator
        self._spoke_indicator(cx, cy, R - 12, 90 - ext, 8, self.gold, width=2)

        # ── Tick marks ────────────────────────────────────────────────────────
        self._tick_ring(cx, cy, R - 4, R + 4, 36, self.cyan_dim, width=1,
                        offset=self.ring_spin[1])
        self._tick_ring(cx, cy, R - 6, R + 6, 6, self.cyan, width=2,
                        offset=self.ring_spin[1])

        # ── Scanner sweep ─────────────────────────────────────────────────────
        for i in range(5):
            col = self._fade(self.cyan, 0.12 - i * 0.02)
            self._arc(cx, cy, R - 18, self.scan_angle - i * 3, 3, col, width=6)

        # ── Rotating bracket arms ─────────────────────────────────────────────
        for i in range(4):
            a = self.ring_spin[0] + i * 90
            self._arc(cx, cy, R - 22, a, 20, self.cyan, width=2)
            self._arc(cx, cy, R - 22, a + 45, 5, self.gold, width=2)

        # ── Inner ring ────────────────────────────────────────────────────────
        self._arc(cx, cy, R - 32, 0, 359, self.cyan, width=1)
        self._dot_ring(cx, cy, R - 32, 24, self.cyan_dim, size=1.5,
                       offset_angle=self.ring_spin[2] * 3)
        self._dot_ring(cx, cy, R - 32, 4, self.cyan, size=2.5,
                       offset_angle=self.ring_spin[2] * 3)

        # ── Spinning hex segments ─────────────────────────────────────────────
        for i in range(6):
            a = self.ring_spin[0] * 2 + i * 60
            self._arc(cx, cy, R - 44, a, 14, self.cyan, width=2)
        for i in range(6):
            a = self.ring_spin[0] * 2 + i * 60 + 30
            self._arc(cx, cy, R - 44, a, 6, self.gold, width=2)

        # ── Core glow ─────────────────────────────────────────────────────────
        glow_r  = int(_R_CORE + 10 + self.pulse * 4)
        glow_col = self._lerp_color("#003344", "#00c8ff", self.pulse * 0.4)
        self._arc(cx, cy, glow_r, 0, 359, glow_col,
                  width=int(6 + self.pulse * 3))
        self._arc(cx, cy, _R_CORE + 4, 0, 359, self.cyan, width=2)

        # ── Core circle ───────────────────────────────────────────────────────
        cr = int(_R_CORE + self.pulse * 3)
        self.canvas.create_oval(
            cx - cr, cy - cr, cx + cr, cy + cr,
            fill="#001a2e", outline=self.cyan, width=2
        )
        inner_r = int(_R_CORE * 0.55 + self.pulse * 3)
        core_col = self._lerp_color("#003355", "#00d4ff", self.pulse)
        self.canvas.create_oval(
            cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r,
            fill=core_col, outline=""
        )
        self.canvas.create_oval(cx - 5, cy - 5, cx + 5, cy + 5,
                                fill="white", outline="")

    def _draw_corner_brackets(self, h):
        c, m, L, th = self.cyan, 10, 22, 2
        W = _W
        segs = [
            [(m, m + L, m, m), (m, m, m + L, m)],
            [(W - m - L, m, W - m, m), (W - m, m, W - m, m + L)],
            [(m, h - m - L, m, h - m), (m, h - m, m + L, h - m)],
            [(W - m - L, h - m, W - m, h - m), (W - m, h - m, W - m, h - m - L)],
        ]
        for pair in segs:
            for seg in pair:
                self.canvas.create_line(*seg, fill=c, width=th)
        for ox, oy in [(m, m), (W - m, m), (m, h - m), (W - m, h - m)]:
            self.canvas.create_oval(ox - 3, oy - 3, ox + 3, oy + 3,
                                    fill=self.gold, outline="")

    def _draw_text_overlay(self, cx, cy, h):
        ts = datetime.now().strftime("%H:%M:%S")

        # ── Header ────────────────────────────────────────────────────────────
        self.canvas.create_text(
            16, 14, text="JARVIS", fill=self.cyan,
            font=("Courier", 11, "bold"), anchor="nw"
        )
        self.canvas.create_text(
            _W - 16, 14, text=ts, fill=self.cyan,
            font=("Courier", 9), anchor="ne"
        )

        # ── Status badge ──────────────────────────────────────────────────────
        scol = self.status_color
        bx1, by1, bx2, by2 = _W - 130, 30, _W - 14, 48
        self.canvas.create_rectangle(bx1, by1, bx2, by2,
                                     outline=scol, width=1, fill="#010810")
        self.canvas.create_text(
            (bx1 + bx2) // 2, (by1 + by2) // 2,
            text=f"● {self.status}",
            fill=scol, font=("Courier", 8, "bold")
        )

        # ── Active-only content (below reactor) ───────────────────────────────
        if self._active or self._cur_height > _H_IDLE + 10:
            alpha = max(0.0, min(1.0, (self._cur_height - _H_IDLE) /
                                      (_H_ACTIVE - _H_IDLE)))
            text_y = cy + _R_OUTER + 18

            # Query
            if self.query:
                q_disp = self.query[:48] + ("…" if len(self.query) > 48 else "")
                self.canvas.create_text(
                    16, text_y,
                    text=f"▸ {q_disp}",
                    fill=self._lerp_color(self.bg_color, self.white, alpha),
                    font=("Courier", 8), anchor="nw", width=_W - 32
                )
                text_y += 28

            # Platforms
            if self.platforms:
                pt = " | ".join(self.platforms)[:44]
                self.canvas.create_text(
                    16, text_y,
                    text=f"▸ {pt}",
                    fill=self._lerp_color(self.bg_color, self.gold, alpha),
                    font=("Courier", 8), anchor="nw", width=_W - 32
                )
                text_y += 24

            # Answer
            if self.answer:
                disp = self.answer
                if len(disp) > self.max_answer_chars:
                    disp = "…" + disp[-self.max_answer_chars:]
                cursor = "█" if int(time.time() * 2) % 2 == 0 else " "
                self.canvas.create_text(
                    16, text_y,
                    text=disp + cursor,
                    fill=self._lerp_color(self.bg_color, "#88ccff", alpha),
                    font=("Courier", 8), anchor="nw",
                    width=_W - 32
                )

        # ── Progress % (always visible when active) ───────────────────────────
        if self.progress > 0:
            self.canvas.create_text(
                16, h - 8,
                text=f"PROGRESS: {self.progress}%",
                fill=self.gold, font=("Courier", 8, "bold"), anchor="sw"
            )

        # ── Footer label ──────────────────────────────────────────────────────
        self.canvas.create_text(
            _W - 16, h - 8,
            text="STARK TECH v7",
            fill=self.cyan_dim, font=("Courier", 7), anchor="se"
        )

    # ── Drawing helpers ───────────────────────────────────────────────────────

    def _arc(self, cx, cy, r, start, extent, color, width=2, style=tk.ARC):
        self.canvas.create_arc(
            cx - r, cy - r, cx + r, cy + r,
            start=start, extent=extent,
            outline=color, width=width, style=style
        )

    def _dot_ring(self, cx, cy, radius, n, color, size=2, offset_angle=0):
        for i in range(n):
            a = math.radians(offset_angle + i * 360 / n)
            x = cx + radius * math.cos(a)
            y = cy - radius * math.sin(a)
            self.canvas.create_oval(x - size, y - size, x + size, y + size,
                                    fill=color, outline="")

    def _tick_ring(self, cx, cy, r_inner, r_outer, n, color, width=1, offset=0):
        for i in range(n):
            a = math.radians(offset + i * 360 / n)
            self.canvas.create_line(
                cx + r_inner * math.cos(a), cy - r_inner * math.sin(a),
                cx + r_outer * math.cos(a), cy - r_outer * math.sin(a),
                fill=color, width=width
            )

    def _spoke_indicator(self, cx, cy, r, angle_deg, length, color, width=2):
        a  = math.radians(angle_deg)
        x1 = cx + r * math.cos(a)
        y1 = cy - r * math.sin(a)
        x2 = cx + (r + length) * math.cos(a)
        y2 = cy - (r + length) * math.sin(a)
        self.canvas.create_line(x1, y1, x2, y2, fill=color, width=width)

    def _fade(self, hex_color, alpha):
        return self._lerp_color(self.bg_color, hex_color, alpha)

    @staticmethod
    def _lerp_color(c1, c2, t):
        t  = max(0.0, min(1.0, t))
        r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
        r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
        return "#{:02x}{:02x}{:02x}".format(
            int(r1 + (r2 - r1) * t),
            int(g1 + (g2 - g1) * t),
            int(b1 + (b2 - b1) * t),
        )


# ── Quick demo ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import time as _time

    hud = JarvisHUD()

    def fake_command(text):
        print(f"[CMD] {text}")
        hud.activate(query=text, platforms=["Google", "YouTube"])
        _time.sleep(0.5)
        hud.set_progress(40)
        hud.update_status("PROCESSING", "#ffaa00")
        _time.sleep(1.0)
        hud.set_progress(80)
        hud.update_answer("Analyzing your request...")
        _time.sleep(1.0)
        hud.set_progress(100)
        hud.update_status("COMPLETE", "#00ff99")
        hud.update_answer("Done. All systems nominal.")
        hud.close(delay=5.0)

    hud.set_command_callback(fake_command)
    hud.show_persistent()

    print("HUD running. Type a command in the widget. Ctrl+C to exit.")
    try:
        while True:
            _time.sleep(0.5)
    except KeyboardInterrupt:
        hud.force_close()
