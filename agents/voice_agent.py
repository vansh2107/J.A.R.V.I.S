import logging
import threading
import queue
import subprocess
import time
import re
from typing import Any, Dict
from core.agent import Agent
from core.personality import personality

class VoiceAgent(Agent):
    """
    Agent responsible for Text-to-Speech (TTS) and sequential speech playback.
    Wraps existing Windows SAPI/PowerShell speech logic.
    Integrated with Personality Layer for adaptive cadence.
    """
    
    def __init__(self):
        super().__init__("voice")
        self.enabled = True
        self.speech_queue = queue.Queue()
        self.active_process = None
        self.worker_thread = None

    def start(self):
        self.running = True
        self.worker_thread = threading.Thread(target=self._speech_worker, daemon=True, name="VoiceAgentWorker")
        self.worker_thread.start()

    def stop(self):
        self.running = False
        self.mute()
        logging.info("Voice Agent: System offline.")

    def _speech_worker(self):
        """Single daemon thread that drains speech_queue one item at a time."""
        while self.running:
            try:
                text = self.speech_queue.get(timeout=1)
                if not self.enabled or text is None:
                    self.speech_queue.task_done()
                    continue

                # Adaptive Rate based on Tone
                rate = 4
                if personality.state.tone == "urgent":
                    rate = 6
                elif personality.state.tone == "quiet":
                    rate = 2
                elif personality.state.mood == "relaxed":
                    rate = 3

                safe = text.replace('"', "'").replace('\n', ' ').replace('\r', '')
                ps_cmd = (
                    'Add-Type -AssemblyName System.Speech; '
                    '$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
                    f'$s.Rate = {rate}; '
                    f'$s.Speak("{safe}");'
                )

                self.active_process = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self.active_process.wait()
                self.active_process = None
                time.sleep(0.3)
                self.speech_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                logging.debug(f"Voice Agent worker error: {e}")
                self.active_process = None

    def speak(self, text: str):
        """Enqueue text for speech."""
        if not self.enabled:
            return

        clean = re.sub(r'\x1b\[[0-9;]*m', '', text).strip()
        if not clean:
            return

        if len(clean) > 1500:
            clean = clean[:1500] + "..."

        self.speech_queue.put(clean)

    def mute(self):
        """Instantly mute all speech and clear the pending queue."""
        self.enabled = False
        if self.active_process:
            try:
                self.active_process.terminate()
                self.active_process.wait(timeout=1)
            except Exception:
                try:
                    self.active_process.kill()
                except Exception:
                    pass
            self.active_process = None

        while not self.speech_queue.empty():
            try:
                self.speech_queue.get_nowait()
                self.speech_queue.task_done()
            except Exception:
                break

    def unmute(self):
        self.enabled = True

    def handle_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        action = task.get("action")
        text = task.get("text")
        
        if action == "speak" and text:
            self.speak(text)
            return {"status": "enqueued", "confidence": 1.0}
        
        elif action == "mute":
            self.mute()
            return {"status": "muted", "confidence": 1.0}
            
        elif action == "unmute":
            self.unmute()
            return {"status": "unmuted", "confidence": 1.0}

        return {"result": None, "confidence": 0.0}

# Singleton instance
voice_agent = VoiceAgent()
