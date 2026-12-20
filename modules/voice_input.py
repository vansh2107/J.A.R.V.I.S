"""
modules/voice_input.py — Shared voice input engine for JARVIS.

Used by:
  - Terminal (Ctrl+L)      → capture + return text, user confirms manually
  - HUD mic button         → toggle continuous listening on/off
  - Web dashboard toggle   → same continuous session, driven from the browser UI

Architecture:
  VoiceInputManager   — singleton, manages recording state, exposes capture()
                        (one-shot) and start_continuous()/stop_continuous()
  SpeechCaptureSession — one active session at a time (prevents double-click spam)
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional


def _tts_busy() -> bool:
    """True while JARVIS is still speaking (active SAPI process or queued text)."""
    try:
        from core import speech_engine as _se
        return _se._active_speech_process is not None or not _se._speech_queue.empty()
    except Exception:
        return False


# ── Session states ────────────────────────────────────────────────────────────

class MicState:
    IDLE       = "idle"
    ADJUSTING  = "adjusting"
    LISTENING  = "listening"
    PROCESSING = "processing"
    ERROR      = "error"


# ── Voice Input Manager ───────────────────────────────────────────────────────

class VoiceInputManager:
    """
    Singleton voice capture engine.

    capture(callback, auto_submit)
      - Runs in a background thread (never blocks UI)
      - Calls on_state_change(MicState) during each phase
      - On success: calls callback(text)
      - auto_submit=True  → HUD mode: callback fires immediately
      - auto_submit=False → Terminal mode: callback fires, caller decides what to do
    """

    _instance: Optional["VoiceInputManager"] = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._init()
            return cls._instance

    def _init(self):
        self._active      = False          # True while a session is running
        self._state       = MicState.IDLE
        self._state_cb: Optional[Callable[[str], None]] = None   # UI state hook
        self._session_lock = threading.Lock()

        # Continuous (toggle) mode: keep listening until stopped.
        self._continuous     = False
        self._continuous_stop = threading.Event()
        self._continuous_thread: Optional[threading.Thread] = None

    # ── Public API ────────────────────────────────────────────────────────────

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def is_continuous(self) -> bool:
        """True while the toggle-driven continuous listening loop is running."""
        return self._continuous

    @property
    def state(self) -> str:
        return self._state

    def set_state_callback(self, cb: Callable[[str], None]) -> None:
        """Register a callback that receives MicState strings on every transition."""
        self._state_cb = cb

    def capture(
        self,
        on_result: Callable[[str], None],
        on_error:  Optional[Callable[[str], None]] = None,
        auto_submit: bool = False,
    ) -> bool:
        """
        Start a voice capture session in a background thread.

        Returns False immediately if a session is already running.
        Returns True if the session was started.

        on_result(text)  — called with recognised text
        on_error(msg)    — called on failure (optional)
        auto_submit      — if True, on_result is called with the raw text
                           and the caller is expected to submit it directly.
                           if False, caller decides (terminal confirmation flow).
        """
        with self._session_lock:
            if self._active:
                logging.debug("VoiceInputManager: session already active, ignoring")
                return False
            self._active = True

        t = threading.Thread(
            target=self._run_session,
            args=(on_result, on_error, auto_submit),
            daemon=True,
            name="VoiceCapture",
        )
        t.start()
        return True

    def capture_blocking(self) -> Optional[str]:
        """
        Synchronous capture for terminal use.
        Blocks the calling thread until speech is recognised or fails.
        Returns the recognised text, or None on failure.
        """
        result_holder: list = [None]
        done = threading.Event()

        def _on_result(text: str):
            result_holder[0] = text
            done.set()

        def _on_error(_msg: str):
            done.set()

        started = self.capture(_on_result, _on_error, auto_submit=False)
        if not started:
            return None

        done.wait(timeout=20)
        return result_holder[0]

    # ── Continuous (toggle) mode ─────────────────────────────────────────────

    def start_continuous(
        self,
        on_result: Callable[[str], None],
        on_error:  Optional[Callable[[str], None]] = None,
    ) -> bool:
        """Toggle ON: keep capturing phrases until stop_continuous().

        Each recognised phrase is passed to on_result from the listening
        thread; errors call on_error and the loop keeps listening. Returns
        False when a session is already running (one-shot or continuous).
        """
        with self._session_lock:
            if self._active or self._continuous:
                return False
            self._active = True
            self._continuous = True
        self._continuous_stop.clear()
        self._continuous_thread = threading.Thread(
            target=self._run_continuous,
            args=(on_result, on_error),
            daemon=True,
            name="VoiceContinuous",
        )
        self._continuous_thread.start()
        return True

    def stop_continuous(self) -> None:
        """Toggle OFF: stop the listening loop after the current phrase."""
        self._continuous_stop.set()
        self._continuous = False

    def toggle_continuous(
        self,
        on_result: Callable[[str], None],
        on_error:  Optional[Callable[[str], None]] = None,
    ) -> bool:
        """Flip continuous mode. Returns the new state (True = listening)."""
        if self._continuous:
            self.stop_continuous()
            self._set_state(MicState.IDLE)
            return False
        return self.start_continuous(on_result, on_error)

    def _run_continuous(
        self,
        on_result: Callable[[str], None],
        on_error:  Optional[Callable[[str], None]],
    ) -> None:
        try:
            while not self._continuous_stop.is_set():
                # Never listen while JARVIS is speaking, or the mic would
                # pick up its own voice and execute its own reply.
                while _tts_busy():
                    if self._continuous_stop.wait(timeout=0.2):
                        return
                try:
                    text = self._do_capture()
                except Exception as e:
                    logging.debug(f"VoiceInputManager continuous error: {e}")
                    self._set_state(MicState.ERROR)
                    if on_error:
                        try:
                            on_error(str(e))
                        except Exception:
                            pass
                    # Pause before retrying so a missing mic doesn't spin.
                    if self._continuous_stop.wait(timeout=2.0):
                        break
                    continue
                if self._continuous_stop.is_set():
                    # Toggled off while a phrase was in flight: drop it.
                    break
                if text:
                    self._set_state(MicState.LISTENING)
                    try:
                        on_result(text)
                    except Exception as e:
                        logging.debug(f"VoiceInputManager on_result error: {e}")
                # Brief pause between phrases to avoid overlapping capture.
                self._continuous_stop.wait(timeout=0.2)
        finally:
            self._continuous = False
            self._continuous_stop.set()
            with self._session_lock:
                self._active = False
            self._set_state(MicState.IDLE)

    # ── Internal session runner ───────────────────────────────────────────────

    def _set_state(self, state: str) -> None:
        self._state = state
        if self._state_cb:
            try:
                self._state_cb(state)
            except Exception as e:
                logging.debug(f"VoiceInputManager state_cb error: {e}")

    def _run_session(
        self,
        on_result: Callable[[str], None],
        on_error:  Optional[Callable[[str], None]],
        auto_submit: bool,
    ) -> None:
        try:
            text = self._do_capture()
            if text:
                self._set_state(MicState.IDLE)
                on_result(text)
            else:
                self._set_state(MicState.ERROR)
                if on_error:
                    on_error("Could not understand. Try again.")
        except Exception as e:
            logging.debug(f"VoiceInputManager session error: {e}")
            self._set_state(MicState.ERROR)
            if on_error:
                on_error(str(e))
        finally:
            with self._session_lock:
                self._active = False
            # Return to IDLE after a short error display pause
            if self._state == MicState.ERROR:
                import time
                time.sleep(1.5)
                self._set_state(MicState.IDLE)

    def _do_capture(self) -> Optional[str]:
        """Core speech recognition logic — reused by both terminal and HUD."""
        try:
            import speech_recognition as sr
        except ImportError:
            raise RuntimeError(
                "SpeechRecognition not installed. Run: pip install SpeechRecognition PyAudio"
            )

        recognizer = sr.Recognizer()
        recognizer.energy_threshold = 300
        recognizer.dynamic_energy_threshold = True

        try:
            import pyaudio  # noqa: F401 — just check it's available
        except ImportError:
            raise RuntimeError("PyAudio not installed. Run: pip install PyAudio")

        with sr.Microphone() as source:
            # Phase 1: noise calibration
            self._set_state(MicState.ADJUSTING)
            recognizer.adjust_for_ambient_noise(source, duration=0.6)

            # Phase 2: listen
            self._set_state(MicState.LISTENING)
            try:
                audio = recognizer.listen(source, timeout=6, phrase_time_limit=10)
            except sr.WaitTimeoutError:
                return None

        # Phase 3: recognise
        self._set_state(MicState.PROCESSING)
        try:
            text = recognizer.recognize_google(audio)
            return text.strip() if text else None
        except sr.UnknownValueError:
            return None
        except sr.RequestError as e:
            raise RuntimeError(f"Google STT unavailable: {e}")


# ── Module-level singleton ────────────────────────────────────────────────────
voice_manager = VoiceInputManager()
