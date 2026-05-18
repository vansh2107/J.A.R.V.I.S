"""
core/speech_engine.py — Decomposed Speech Synthesis & TTS Engine
─────────────────────────────────────────────────────────────────────────────
Isolates background worker threads, queue pooling, secure base64 PowerShell
SAPI COM synthesizer invocations, and dynamic muting states.
"""

from __future__ import annotations

import base64
import logging
import queue
import subprocess
import threading
import time
from typing import Optional, Tuple, Union

log = logging.getLogger("jarvis.speech_engine")

_speech_queue: queue.Queue[Union[str, Tuple[str, str]]] = queue.Queue()
_active_speech_process: Optional[subprocess.Popen] = None
_tts_state = {"enabled": True}


def _speech_worker() -> None:
    """Daemon worker draining the queue and executing secure SAPI synthesis."""
    global _active_speech_process
    while True:
        item = _speech_queue.get()
        try:
            if not _tts_state["enabled"] or item is None:
                continue

            text, voice = item if isinstance(item, tuple) else (item, "male")
            
            # Base64 encode all speech texts to completely prevent shell injections
            encoded_bytes = base64.b64encode(text.encode("utf-8"))
            b64_text = encoded_bytes.decode("ascii")
            
            # Dynamic voice gender selection in SAPI
            voice_select = ""
            if voice == "female":
                voice_select = (
                    '$v = $s.GetInstalledVoices() | '
                    "Where-Object { $_.VoiceInfo.Gender -eq 'Female' } | "
                    'Select-Object -First 1; '
                    'if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; '
                )

            ps_cmd = (
                'Add-Type -AssemblyName System.Speech; '
                '$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
                f'{voice_select}'
                '$s.Rate = 4; '
                f'$b = [System.Convert]::FromBase64String("{b64_text}"); '
                '$t = [System.Text.Encoding]::UTF8.GetString($b); '
                '$s.Speak($t);'
            )

            _active_speech_process = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            _active_speech_process.wait()
            _active_speech_process = None
            time.sleep(0.3)
        except Exception as e:
            log.debug(f"SpeechEngine: Worker thread experienced error: {e}")
            _active_speech_process = None
        finally:
            _speech_queue.task_done()


# Initialize the daemon background worker on load
threading.Thread(target=_speech_worker, daemon=True, name="SpeechWorker").start()


def speak(text: str, voice: str = "male") -> None:
    """Enqueue raw string text to be synthesized by background workers."""
    if _tts_state["enabled"]:
        _speech_queue.put((text, voice))


def speak_female(text: str) -> None:
    """Enqueue speech routed specifically through a female voice synthesizer."""
    speak(text, voice="female")


def mute_voice() -> None:
    """Mute speech generation, terminate active processes immediately, and drain queues."""
    _tts_state["enabled"] = False
    global _active_speech_process
    if _active_speech_process is not None:
        try:
            _active_speech_process.terminate()
        except Exception:
            pass
        _active_speech_process = None
    
    # Drain any remaining spoken turns
    while not _speech_queue.empty():
        try:
            _speech_queue.get_nowait()
            _speech_queue.task_done()
        except queue.Empty:
            break


def unmute_voice() -> None:
    """Re-enable audio speech output generation."""
    _tts_state["enabled"] = True


def is_tts_enabled() -> bool:
    """Query state of audio output engine."""
    return _tts_state["enabled"]


def wait_for_tts_drain(timeout: float = 90.0) -> None:
    """Block execution thread until all enqueued text items have been spoken."""
    t0 = time.time()
    while not _speech_queue.empty():
        if time.time() - t0 > timeout:
            break
        time.sleep(0.1)
