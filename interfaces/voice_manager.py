import os
import json
import time
import re
import sys
import logging
import requests
import urllib.parse
import subprocess
import threading
import datetime
from datetime import datetime, timedelta
import psutil
import pygetwindow as gw
import pyautogui
import pyperclip
import win32gui
from typing import Optional, Dict, Any, List, Tuple
import itertools
from utilities.colors import Colors
from modules.action_context import action_ctx, ActionType, PendingAction

class VoiceManager:
    """# NEW: Handles Speech-to-Text with manual confirmation."""
    
    @staticmethod
    def capture_voice_input(output: Optional[Any] = None) -> Optional[str]:
        """# NEW: Captures audio and converts to text without auto-execution."""
        try:
            import speech_recognition as sr
        except ImportError:
            from core.output import NullOutputSink

            sink = output if output is not None else NullOutputSink()
            sink.say("Speech recognition library not found. Please run: pip install SpeechRecognition PyAudio", Colors.RED)
            return None

        recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                # 1. Adjust for noise
                sys.stdout.write(f"\r{Colors.YELLOW}JARVIS: Adjusting for background noise...{Colors.END}")
                sys.stdout.flush()
                recognizer.adjust_for_ambient_noise(source, duration=0.8)
                
                # 2. Listen
                sys.stdout.write(f"\r{Colors.CYAN}{Colors.BOLD}JARVIS: Listening... (Speak now){Colors.END}       ")
                sys.stdout.flush()
                audio = recognizer.listen(source, timeout=5, phrase_time_limit=8)
                
                # 3. Process
                sys.stdout.write(f"\r{Colors.GREEN}JARVIS: Processing...{Colors.END}                         ")
                sys.stdout.flush()
                
                text = recognizer.recognize_google(audio)
                return text.strip()
                
        except Exception as e:
            error_msg = "Could not understand, try again"
            if "pyaudio" in str(e).lower():
                error_msg = "Microphone error: PyAudio not installed or no mic found."
            elif "timeout" in str(type(e)).lower():
                error_msg = "Listening timed out."
            
            sys.stdout.write(f"\r{Colors.RED}JARVIS: {error_msg}{Colors.END}                         ")
            sys.stdout.flush()
            time.sleep(1.5)
            return None
