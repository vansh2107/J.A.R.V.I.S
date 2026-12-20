"""
jarvis_hud.py — Persistent always-on JARVIS HUD widget with state machine.

States: IDLE → LISTENING → THINKING → EXECUTING → SUCCESS → ERROR → IDLE
  • Persistent layer : reactor animation, clock, stats bar, command input
  • Transient layer  : query text, platforms, answer, progress bar
  • Auto-reset       : transient layer clears after SUCCESS/ERROR with smooth fade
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

# ── HUD State Machine ─────────────────────────────────────────────────────────

from enum import Enum, auto

class HUDState(Enum):
    IDLE      = auto()
    LISTENING = auto()
    THINKING  = auto()
    EXECUTING = auto()
    SUCCESS   = auto()
    ERROR     = auto()

# State → (status label, status color, radar speed multiplier)
_STATE_PROFILE = {
    HUDState.IDLE:      ("STANDBY",    "#00d4ff", 1.0),
    HUDState.LISTENING: ("LISTENING",  "#00ff99", 1.4),
    HUDState.THINKING:  ("THINKING",   "#ffaa00", 2.0),
    HUDState.EXECUTING: ("EXECUTING",  "#ffaa00", 2.5),
    HUDState.SUCCESS:   ("COMPLETE",   "#00ff99", 1.2),
    HUDState.ERROR:     ("ERROR",      "#ff3300", 1.2),
}

# How long SUCCESS / ERROR stays visible before auto-reset (seconds)
_RESET_DELAY_SUCCESS = 2.0
_RESET_DELAY_ERROR   = 3.0

# ── Layout constants ──────────────────────────────────────────────────────────
_W          = 420          # fixed width (wider for stats)
_H_IDLE     = 260          # collapsed height (taller for stats bar)
_H_ACTIVE   = 500          # expanded height (extra room: stats + content)
_MARGIN     = 12           # gap from screen edge
_FPS        = 30
_FRAME_MS   = 1000 // _FPS
_EXPAND_MS  = 300          # height animation duration
_IDLE_DELAY = 5.0          # seconds before collapsing after close()

# Arc reactor geometry (scaled for 420 px width)
_CX         = _W // 2      # 210
_CY_IDLE    = 100          # reactor centre-y in idle state
_CY_ACTIVE  = 100          # reactor stays fixed — content flows below stats bar
_R_OUTER    = 70           # outermost ring radius
_R_CORE     = 28           # core circle radius

# Stats bar is always pinned just below the reactor in idle zone
_STATS_BAR_Y = _CY_IDLE + _R_OUTER + 18   # ~188 — separator line top
_STATS_BAR_H = 52                          # label + value + fill-bar
# Active content starts below the stats bar with a gap
_CONTENT_Y   = _STATS_BAR_Y + _STATS_BAR_H + 10  # ~250

_DRAG_HANDLE_H    = 30                  # height of the drag handle bar at top
_DRAG_HANDLE_FILE = "logs/hud_position.json" # persisted window position

# ── System stats polling ──────────────────────────────────────────────────────
_stats_cache = {"cpu": 0.0, "gpu": 0.0, "battery": 0, "charging": False, "focus": 0.5, "stress": 0.2, "frustration": False}
_stats_lock  = threading.Lock()
_wmi_client  = None
_wmi_failed  = False

def _poll_stats():
    """Background thread: refresh CPU / GPU / battery / cognitive focus every 2 s."""
    global _wmi_client, _wmi_failed
    while True:
        try:
            import psutil
            cpu = psutil.cpu_percent(interval=None)
            bat = psutil.sensors_battery()
            bat_pct     = int(bat.percent)    if bat else 0
            bat_charging = bat.power_plugged  if bat else False
        except Exception:
            cpu, bat_pct, bat_charging = 0.0, 0, False

        gpu = 0.0
        try:
            import subprocess, re
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=utilization.gpu",
                 "--format=csv,noheader,nounits"],
                timeout=2, stderr=subprocess.DEVNULL
            ).decode().strip()
            gpu = float(out.split("\n")[0].strip())
        except Exception:
            if not _wmi_failed:
                try:
                    import wmi
                    if _wmi_client is None:
                        # Initialize WMI interface once
                        import pythoncom
                        pythoncom.CoInitialize()
                        _wmi_client = wmi.WMI(namespace="root\\OpenHardwareMonitor")
                    
                    sensors = _wmi_client.Sensor()
                    for s in sensors:
                        if s.SensorType == "Load" and "GPU" in s.Name:
                            gpu = float(s.Value)
                            break
                except Exception:
                    _wmi_failed = True
                    gpu = 0.0

        # Dynamic cognitive tracking ingest from VERONICA DI singletons
        focus, stress, frustration = 0.5, 0.2, False
        try:
            from veronica.di import container as _v_container
            from veronica.cognition.tracker import VeronicaCognitiveStateTracker as _v_Tracker
            _v_tracker = _v_container.resolve(_v_Tracker)
            if _v_tracker:
                _v_state = getattr(_v_tracker, "_cached_state", None)
                if _v_state:
                    focus = _v_state.focus_level
                    stress = _v_state.stress_level
                    frustration = _v_state.frustration_loop_detected
        except Exception:
            pass

        with _stats_lock:
            _stats_cache["cpu"]      = cpu
            _stats_cache["gpu"]      = gpu
            _stats_cache["battery"]  = bat_pct
            _stats_cache["charging"] = bat_charging
            _stats_cache["focus"]    = focus
            _stats_cache["stress"]   = stress
            _stats_cache["frustration"] = frustration

        time.sleep(2)

# Start stats polling once at module load
threading.Thread(target=_poll_stats, daemon=True, name="HUD-Stats").start()


class JarvisHUD:
    # ── Construction ─────────────────────────────────────────────────────────
    def __init__(self):
        self.root   = None
        self.canvas = None
        self._cmd_var    = None
        self._cmd_entry  = None
        self._cmd_cb     = None

        # ── Persistent layer (never cleared) ─────────────────────────────────
        self.status       = "STANDBY"
        self.status_color = "#00d4ff"

        # ── Transient layer (cleared on reset) ───────────────────────────────
        self.query     = ""
        self.platforms = []
        self.answer    = ""
        self.progress  = 0

        # ── State machine ─────────────────────────────────────────────────────
        self._hud_state   = HUDState.IDLE
        self._reset_timer: threading.Timer = None   # auto-reset after SUCCESS/ERROR
        self._flash_text  = ""                      # "TASK COMPLETE" flash
        self._flash_until = 0.0                     # epoch time when flash expires
        self._radar_speed = 1.0                     # multiplier for scan_angle speed

        # ── Window state ──────────────────────────────────────────────────────
        self._active       = False
        self._force_closed = False
        self._idle_timer   = None
        self._ready        = threading.Event()

        self._cur_height = _H_IDLE
        self._tgt_height = _H_IDLE

        # ── Animation state ───────────────────────────────────────────────────
        self.rotation   = 0.0
        self.scan_angle = 0.0
        self.ring_spin  = [0.0, 0.0, 0.0]
        self.pulse      = 0.0
        self.tick       = 0
        self._anim_id   = None

        # ── Colours ───────────────────────────────────────────────────────────
        self.bg_color  = "#020b14"
        self.cyan      = "#00d4ff"
        self.cyan_dim  = "#004466"
        self.gold      = "#ffaa00"
        self.gold_dim  = "#553300"
        self.white     = "#e8f4ff"
        self.green     = "#00ff99"

        self.max_answer_chars = 200

        # ── Mic button state ──────────────────────────────────────────────────
        self._mic_state   = "idle"      # idle | adjusting | listening | processing | error
        self._mic_pulse   = 0.0         # 0-1 glow animation value
        self._mic_btn     = None        # Canvas widget tag for hit-testing
        self._mic_canvas  = None        # separate tk.Canvas for the mic button

        # ── Drag state ────────────────────────────────────────────────────────
        self._drag_data = {"x": 0, "y": 0, "dragging": False}

    # ── Public API ────────────────────────────────────────────────────────────

    # ── Public API ────────────────────────────────────────────────────────────

    def set_command_callback(self, fn):
        """Register fn(text) to be called when the user submits a command."""
        self._cmd_cb = fn

    # ── State Machine API ─────────────────────────────────────────────────────

    def set_state(self, state: HUDState) -> None:
        """Transition to a new HUD state. Thread-safe."""
        label, color, speed = _STATE_PROFILE[state]
        self._hud_state   = state
        self.status       = label
        self.status_color = color
        self._radar_speed = speed

        # Cancel any pending auto-reset
        if self._reset_timer:
            self._reset_timer.cancel()
            self._reset_timer = None

        # Schedule auto-reset after terminal states
        if state == HUDState.SUCCESS:
            self._flash_text  = "✓ TASK COMPLETE"
            self._flash_until = time.time() + 1.5
            self._reset_timer = threading.Timer(_RESET_DELAY_SUCCESS, self.reset_to_idle)
            self._reset_timer.daemon = True
            self._reset_timer.start()
        elif state == HUDState.ERROR:
            self._flash_text  = "✗ TASK FAILED"
            self._flash_until = time.time() + 2.0
            self._reset_timer = threading.Timer(_RESET_DELAY_ERROR, self.reset_to_idle)
            self._reset_timer.daemon = True
            self._reset_timer.start()
        else:
            self._flash_text  = ""
            self._flash_until = 0.0

    def reset_to_idle(self) -> None:
        """Clear transient layer and return to IDLE state."""
        # Clear transient content
        self.query     = ""
        self.platforms = []
        self.answer    = ""
        self.progress  = 0
        self._flash_text  = ""
        self._flash_until = 0.0
        # Apply IDLE profile
        label, color, speed = _STATE_PROFILE[HUDState.IDLE]
        self._hud_state   = HUDState.IDLE
        self.status       = label
        self.status_color = color
        self._radar_speed = speed
        # Collapse window
        self._collapse_to_idle()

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
        self._cancel_idle_timer()
        self._set_active(True)
        self.set_state(HUDState.THINKING)

    def update_status(self, status, color=None):
        self.status = status
        if color:
            self.status_color = color

    def mark_success(self) -> None:
        """Call after a command completes successfully — triggers auto-reset."""
        self.set_state(HUDState.SUCCESS)

    def mark_error(self) -> None:
        """Call after a command fails — triggers auto-reset."""
        self.set_state(HUDState.ERROR)

    def update_platforms(self, platforms):
        self.platforms = platforms

    def update_answer(self, answer):
        self.answer = answer

    def set_progress(self, progress):
        self.progress = max(0, min(100, int(progress)))

    def close(self, delay=0.0):
        """Signal command completion. Triggers SUCCESS state → auto-reset."""
        if not TKINTER_AVAILABLE:
            return
        if delay > 0:
            self._cancel_idle_timer()
            self._idle_timer = threading.Timer(delay, self.reset_to_idle)
            self._idle_timer.daemon = True
            self._idle_timer.start()
        else:
            self.reset_to_idle()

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
        self._set_active(False)
        # Only reset status if we're already in IDLE (don't override SUCCESS flash)
        if self._hud_state == HUDState.IDLE:
            self.status       = "STANDBY"
            self.status_color = self.cyan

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
        """Build the command entry bar + mic button at the bottom of the HUD."""
        bar = tk.Frame(self.root, bg="#010d1a", height=36)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)

        self._cmd_var = tk.StringVar()

        # ── Mic button (right side, 36×36 canvas) ────────────────────────────
        _MIC_W = 38
        self._mic_canvas = tk.Canvas(
            bar,
            width=_MIC_W, height=34,
            bg="#010d1a",
            highlightthickness=0,
            cursor="hand2",
        )
        self._mic_canvas.pack(side="right", padx=(0, 4), pady=1)
        self._mic_canvas.bind("<ButtonPress-1>", self._on_mic_click)
        self._mic_canvas.bind("<Enter>",  lambda e: self._mic_canvas.config(cursor="hand2"))
        self._mic_canvas.bind("<Leave>",  lambda e: None)
        self._draw_mic_button()   # initial draw

        # ── Text entry (fills remaining space) ───────────────────────────────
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
        self._cmd_entry.pack(side="left", fill="both", expand=True, padx=(6, 2), pady=6)

        # Placeholder
        self._set_placeholder()
        self._cmd_entry.bind("<FocusIn>",  self._on_entry_focus_in)
        self._cmd_entry.bind("<FocusOut>", self._on_entry_focus_out)
        self._cmd_entry.bind("<Return>",   self._on_entry_submit)
        self._cmd_entry.focus_set()

    # ── Mic button drawing & interaction ─────────────────────────────────────

    # Mic icon paths (relative to button centre 19, 17)
    _MIC_BODY = [  # rounded rectangle body
        (14, 6), (14, 17), (14, 22), (24, 22), (24, 17), (24, 6),
    ]

    def _draw_mic_button(self) -> None:
        """Redraw the mic button canvas based on current _mic_state."""
        c = self._mic_canvas
        c.delete("all")

        state = self._mic_state
        cx, cy = 19, 17   # button centre

        # ── Colour scheme per state ───────────────────────────────────────────
        if state == "idle":
            ring_col  = "#004466"
            icon_col  = "#00d4ff"
            bg_col    = "#010d1a"
            glow_r    = 0
        elif state == "adjusting":
            ring_col  = "#005566"
            icon_col  = "#00aacc"
            bg_col    = "#010d1a"
            glow_r    = 0
        elif state == "listening":
            p         = self._mic_pulse
            ring_col  = self._lerp_color("#003344", "#00ff99", p)
            icon_col  = "#00ff99"
            bg_col    = self._lerp_color("#010d1a", "#001a0a", p * 0.6)
            glow_r    = int(4 + p * 6)
        elif state == "processing":
            p         = self._mic_pulse
            ring_col  = self._lerp_color("#332200", "#ffaa00", p)
            icon_col  = "#ffaa00"
            bg_col    = "#010d1a"
            glow_r    = int(2 + p * 4)
        else:  # error
            ring_col  = "#ff3300"
            icon_col  = "#ff3300"
            bg_col    = "#010d1a"
            glow_r    = 0

        # Background
        c.create_rectangle(0, 0, 38, 34, fill=bg_col, outline="")

        # Outer glow ring (listening / processing only)
        if glow_r > 0:
            c.create_oval(
                cx - 14 - glow_r, cy - 14 - glow_r,
                cx + 14 + glow_r, cy + 14 + glow_r,
                outline=ring_col, width=1,
            )

        # Button circle border
        c.create_oval(cx - 13, cy - 13, cx + 13, cy + 13,
                      outline=ring_col, width=1, fill="#010d1a")

        # ── Mic icon ──────────────────────────────────────────────────────────
        # Body: rounded rect (approximated with oval + rect)
        c.create_oval(cx - 5, cy - 11, cx + 5, cy - 3,
                      fill=icon_col, outline="")
        c.create_rectangle(cx - 5, cy - 7, cx + 5, cy + 1,
                           fill=icon_col, outline="")
        c.create_oval(cx - 5, cy - 3, cx + 5, cy + 5,
                      fill=icon_col, outline="")

        # Stand arc (bottom of mic)
        c.create_arc(cx - 9, cy - 4, cx + 9, cy + 12,
                     start=0, extent=-180,
                     outline=icon_col, width=2, style="arc")

        # Stem line
        c.create_line(cx, cy + 8, cx, cy + 12,
                      fill=icon_col, width=2)

        # Base line
        c.create_line(cx - 5, cy + 12, cx + 5, cy + 12,
                      fill=icon_col, width=2)

        # Listening: pulsing rings around the icon
        if state == "listening":
            p = self._mic_pulse
            for i, r in enumerate([16, 20]):
                alpha = max(0.0, p - i * 0.3)
                if alpha > 0:
                    col = self._lerp_color("#010d1a", "#00ff99", alpha * 0.5)
                    c.create_oval(cx - r, cy - r, cx + r, cy + r,
                                  outline=col, width=1)

        # Processing: spinning arc
        if state == "processing":
            import math as _math
            angle = (self._mic_pulse * 360) % 360
            c.create_arc(cx - 15, cy - 15, cx + 15, cy + 15,
                         start=angle, extent=120,
                         outline=icon_col, width=2, style="arc")

        # Error: X overlay
        if state == "error":
            c.create_line(cx - 6, cy - 6, cx + 6, cy + 6,
                          fill="#ff3300", width=2)
            c.create_line(cx + 6, cy - 6, cx - 6, cy + 6,
                          fill="#ff3300", width=2)

    def _on_mic_click(self, _event=None) -> None:
        """Handle mic button click — toggle continuous voice listening."""
        from modules.voice_input import voice_manager, MicState

        # Wire state changes to button redraws
        def _on_state(state: str):
            self._mic_state = state
            # Update entry border colour to signal listening
            if self.root:
                try:
                    if state == MicState.LISTENING:
                        self._cmd_entry.config(highlightbackground="#00ff99",
                                               highlightcolor="#00ff99")
                        self._cmd_var.set("Listening... (click mic to stop)")
                        self._cmd_entry.config(fg="#00ff99")
                    elif state == MicState.ADJUSTING:
                        self._cmd_var.set("Adjusting mic...")
                    elif state == MicState.PROCESSING:
                        self._cmd_entry.config(highlightbackground="#ffaa00",
                                               highlightcolor="#ffaa00")
                        self._cmd_var.set("Processing...")
                        self._cmd_entry.config(fg="#ffaa00")
                    elif state == MicState.ERROR:
                        self._cmd_entry.config(highlightbackground="#ff3300",
                                               highlightcolor="#ff3300")
                        self._cmd_var.set("Voice input failed")
                        self._cmd_entry.config(fg="#ff3300")
                        # Reset entry after 2 s
                        def _reset_entry():
                            import time as _t; _t.sleep(2)
                            if self.root:
                                self._set_placeholder()
                                self._cmd_entry.config(
                                    highlightbackground="#003344",
                                    highlightcolor=self.cyan)
                        threading.Thread(target=_reset_entry, daemon=True).start()
                    else:  # idle
                        self._cmd_entry.config(highlightbackground="#003344",
                                               highlightcolor=self.cyan)
                        self._set_placeholder()
                        self.set_state(HUDState.IDLE)
                except Exception:
                    pass

        voice_manager.set_state_callback(_on_state)

        def _on_result(text: str):
            """Auto-submit: inject text and fire command immediately."""
            if not text:
                return
            # Show recognised text briefly
            if self.root:
                try:
                    self._cmd_var.set(text)
                    self._cmd_entry.config(fg=self.cyan,
                                           highlightbackground="#003344",
                                           highlightcolor=self.cyan)
                except Exception:
                    pass
            # Small visual pause so user sees what was recognised
            import time as _t; _t.sleep(0.4)
            # Auto-submit
            self._submit_text(text)
            # _submit_text closes the HUD; re-open it for the next phrase
            if voice_manager.is_continuous:
                self.activate(query="Voice mode active", platforms=["Voice"])
                self.set_state(HUDState.LISTENING)

        def _on_error(msg: str):
            pass  # state callback already handles UI

        # Toggle: second click stops the continuous session.
        if voice_manager.is_continuous:
            voice_manager.stop_continuous()
            self._mic_state = MicState.IDLE
            self.set_state(HUDState.IDLE)
            return

        # Keep the HUD expanded while continuous listening is on.
        if voice_manager.start_continuous(on_result=_on_result, on_error=_on_error):
            self.activate(query="Voice mode active", platforms=["Voice"])
            self.set_state(HUDState.LISTENING)
        else:
            self.update_status("MIC BUSY", "#ffaa00")

    def _submit_text(self, text: str) -> None:
        """Inject text into the command pipeline (same as pressing Enter)."""
        if not text or not text.strip():
            return
        self._cmd_var.set("")
        self._cmd_entry.config(fg=self.cyan)
        self._set_placeholder()
        self.set_state(HUDState.THINKING)
        if self._cmd_cb:
            threading.Thread(
                target=self._cmd_cb, args=(text.strip(),), daemon=True
            ).start()
        self.close(delay=4.0)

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
            self.set_state(HUDState.LISTENING)
            if self._cmd_cb:
                threading.Thread(
                    target=self._cmd_cb, args=(text,), daemon=True
                ).start()
            # Auto-reset after 4 s if nothing else resets it
            self.close(delay=4.0)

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
            spd = self._radar_speed
            self.rotation    = (self.rotation    + 0.8 * spd)  % 360
            self.scan_angle  = (self.scan_angle  + 1.2 * spd)  % 360
            self.ring_spin[0]= (self.ring_spin[0]+ 0.5 * spd)  % 360
            self.ring_spin[1]= (self.ring_spin[1]- 0.3 * spd)  % 360
            self.ring_spin[2]= (self.ring_spin[2]+ 0.15 * spd) % 360
            self.pulse       = 0.5 + 0.5 * math.sin(self.tick * 0.08)

            # Mic pulse (faster when active)
            mic_spd = 0.15 if self._mic_state == "idle" else 0.25
            self._mic_pulse = 0.5 + 0.5 * math.sin(self.tick * mic_spd)
            # Redraw mic button every frame (it's a separate canvas widget)
            if self._mic_canvas:
                try:
                    self._draw_mic_button()
                except Exception:
                    pass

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
        cy  = _CY_IDLE   # reactor stays fixed at idle position always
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

        # ── Flash text (SUCCESS / ERROR) ──────────────────────────────────────
        if self._flash_text and time.time() < self._flash_until:
            # Fade alpha based on remaining time
            remaining = self._flash_until - time.time()
            total     = 1.5 if self._hud_state == HUDState.SUCCESS else 2.0
            alpha     = min(1.0, remaining / max(total * 0.4, 0.1))
            fcol = self._lerp_color(self.bg_color, self.status_color, alpha)
            self.canvas.create_text(
                _W // 2, _DRAG_HANDLE_H + 10,
                text=self._flash_text,
                fill=fcol, font=("Courier", 9, "bold")
            )

        # ── System stats bar — always at fixed position below reactor ─────────
        self._draw_stats_bar()

        # ── Active-only content — always starts below the stats bar ───────────
        if self._active or self._cur_height > _H_IDLE + 10:
            alpha = max(0.0, min(1.0, (self._cur_height - _H_IDLE) /
                                      (_H_ACTIVE - _H_IDLE)))
            text_y = _CONTENT_Y   # fixed start — never overlaps stats bar

            # Separator between stats and content
            self.canvas.create_line(
                16, text_y - 6, _W - 16, text_y - 6,
                fill=self.cyan_dim, width=1, dash=(4, 4)
            )

            # Query
            if self.query:
                q_disp = self.query[:52] + ("…" if len(self.query) > 52 else "")
                self.canvas.create_text(
                    16, text_y,
                    text=f"▸ {q_disp}",
                    fill=self._lerp_color(self.bg_color, self.white, alpha),
                    font=("Courier", 8), anchor="nw", width=_W - 32
                )
                text_y += 30

            # Platforms
            if self.platforms:
                pt = " | ".join(self.platforms)[:50]
                self.canvas.create_text(
                    16, text_y,
                    text=f"▸ {pt}",
                    fill=self._lerp_color(self.bg_color, self.gold, alpha),
                    font=("Courier", 8), anchor="nw", width=_W - 32
                )
                text_y += 26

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

        # ── Progress bar (bottom of canvas, above footer) ─────────────────────
        if self.progress > 0:
            pb_y  = h - 22          # top of progress bar row
            pb_x1 = 16
            pb_x2 = _W - 16
            pb_w  = pb_x2 - pb_x1

            # Background track
            self.canvas.create_rectangle(
                pb_x1, pb_y, pb_x2, pb_y + 6,
                fill="#001a2e", outline=self.gold_dim, width=1
            )
            # Fill
            fill_w = max(4, int(pb_w * self.progress / 100))
            self.canvas.create_rectangle(
                pb_x1, pb_y, pb_x1 + fill_w, pb_y + 6,
                fill=self.gold, outline=""
            )
            # Label left of bar
            self.canvas.create_text(
                pb_x1, pb_y - 2,
                text=f"PROGRESS: {self.progress}%",
                fill=self.gold, font=("Courier", 7, "bold"), anchor="sw"
            )

        # ── Footer label ──────────────────────────────────────────────────────
        self.canvas.create_text(
            _W - 16, h - 4,
            text="STARK TECH",
            fill=self.cyan_dim, font=("Courier", 7), anchor="se"
        )

    def _draw_stats_bar(self):
        """Draw CPU / GPU / Battery stats — pinned at fixed Y below reactor."""
        with _stats_lock:
            cpu = _stats_cache["cpu"]
            focus = _stats_cache.get("focus", 0.5) * 100.0
            stress = _stats_cache.get("stress", 0.2) * 100.0
            frustration = _stats_cache.get("frustration", False)
            bat = _stats_cache["battery"]
            charging = _stats_cache["charging"]

        bar_y = _STATS_BAR_Y   # fixed — never shifts

        # Top separator line
        self.canvas.create_line(
            16, bar_y, _W - 16, bar_y,
            fill=self.cyan_dim, width=1
        )

        col_w  = (_W - 32) // 4
        labels = ["CPU", "FCS", "STR", "BAT"]
        values = [cpu, focus, stress, float(bat)]
        bar_w  = col_w - 14   # fill-bar width (scaled for 4 columns)
        bar_h  = 6            # fill-bar height

        for i, (label, val) in enumerate(zip(labels, values)):
            x0 = 16 + i * col_w
            cx = x0 + col_w // 2

            # Colour logic
            if label == "BAT":
                t   = val / 100.0
                col = self._lerp_color("#ff3300", self.green, t)
                pct_str = f"{int(val)}%"
                if charging:
                    pct_str += " ⚡"
            elif label == "FCS":
                t = val / 100.0
                col = self._lerp_color("#ffaa00", self.green, t)
                pct_str = f"{int(val)}%"
            elif label == "STR":
                t = val / 100.0
                col = self._lerp_color(self.green, "#ff3300", t)
                pct_str = f"{int(val)}%"
                if frustration and int(time.time() * 2) % 2 == 0:
                    col = "#ff3300"
                    pct_str = "ERR ⚠"
            else:
                t   = val / 100.0
                col = self._lerp_color(self.green, "#ff4400",
                                       max(0.0, (t - 0.5) * 2))
                if t > 0.8:
                    col = "#ff3300"
                pct_str = f"{int(val)}%"

            # Label (e.g. "CPU")
            self.canvas.create_text(
                cx, bar_y + 6,
                text=label,
                fill=self.cyan, font=("Courier", 8, "bold"), anchor="n"
            )

            # Percentage value
            self.canvas.create_text(
                cx, bar_y + 20,
                text=pct_str,
                fill=col, font=("Courier", 10, "bold"), anchor="n"
            )

            # Mini fill-bar
            bx = x0 + (col_w - bar_w) // 2
            by = bar_y + 36
            self.canvas.create_rectangle(
                bx, by, bx + bar_w, by + bar_h,
                fill="#001a2e", outline=self.cyan_dim, width=1
            )
            fill_w = max(2, int(bar_w * val / 100.0))
            self.canvas.create_rectangle(
                bx, by, bx + fill_w, by + bar_h,
                fill=col, outline=""
            )

        # Bottom separator line
        self.canvas.create_line(
            16, bar_y + _STATS_BAR_H, _W - 16, bar_y + _STATS_BAR_H,
            fill=self.cyan_dim, width=1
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
