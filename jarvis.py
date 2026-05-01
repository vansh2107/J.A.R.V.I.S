import win32gui
import win32process
import psutil
import pyautogui
import time
import logging
import os
import webbrowser
import threading
import difflib
import shutil
import subprocess
import requests
import json
import msvcrt
import sys
from datetime import datetime
from typing import Optional, Tuple, Dict, List
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# ANSI Colors for Terminal
class Colors:
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    ORANGE = '\033[38;5;208m'
    BOLD = '\033[1m'
    END = '\033[0m'

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | JARVIS: %(message)s',
    datefmt='%H:%M:%S'
)

# Silence noisy third-party loggers that pollute the terminal
for _noisy_logger in ("comtypes", "comtypes.client", "comtypes.server"):
    logging.getLogger(_noisy_logger).setLevel(logging.CRITICAL)

# # NEW: Voice Output System
# # NEW: Voice output via Windows SAPI (PowerShell) — Sequential speech queue
#         to ensure one output completes before the next begins.
_tts_state = {"enabled": True}   # mutable so speak() sees changes without global
_speech_lock = threading.Lock()  # NEW: Lock to ensure sequential speech


def speak(text: str):
    """Speak text using Windows SAPI via PowerShell. Sequential with pause between outputs."""
    if not _tts_state["enabled"]:
        return

    import re as _re
    clean = _re.sub(r'\x1b\[[0-9;]*m', '', text).strip()
    if not clean:
        return
    if len(clean) > 400:
        clean = clean[:400] + "..."

    # Escape double-quotes so PowerShell string is safe
    safe = clean.replace('"', "'").replace('\n', ' ').replace('\r', '')

    ps_cmd = (
        'Add-Type -AssemblyName System.Speech; '
        '$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
        '$s.Rate = 1; '
        f'$s.Speak("{safe}");'
    )

    def _run():
        # NEW: Acquire lock to ensure only one speech at a time
        with _speech_lock:
            try:
                subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                # NEW: Pause for 1 second after speech completes
                time.sleep(1)
            except Exception as e:
                logging.debug(f"speak() error: {e}")

    threading.Thread(target=_run, daemon=True).start()


def jarvis_say(text: str, color: str = ""):
    """Single entry-point for all JARVIS user-facing responses.
    Prints the coloured line to the terminal AND speaks the plain text.
    """
    print(f"JARVIS: {color}{text}{Colors.END if color else ''}")
    speak(text)


# # NEW: Loading Animation System
class LoadingAnimation:
    """Handles the 'Thinking...' display and ensures clean termination."""
    def __init__(self, message="Thinking"):
        self.message = message
        self.thinking_active = True # NEW: Flag to control animation
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._animate, daemon=True)

    def _animate(self):
        chars = [".  ", ".. ", "...", "   "]
        i = 0
        while not self.stop_event.is_set() and self.thinking_active:
            sys.stdout.write(f"\rJARVIS: {self.message}{chars[i % len(chars)]}")
            sys.stdout.flush()
            time.sleep(0.4)
            i += 1
        
        # UPDATED: Overwrite with spaces AND move to a fresh line to avoid any overlap
        sys.stdout.write("\r" + " " * 100 + "\r\n")
        sys.stdout.flush()

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        # UPDATED: Stop thinking BEFORE printing response
        self.thinking_active = False
        self.stop_event.set()
        # NEW: Mandatory join to ensure animation fully stops and line is cleared
        self.thread.join()

# # NEW: Memory System
class JarvisMemory:
    """# NEW: Persistent memory system for context-aware commands."""
    MEMORY_FILE = "memory.json"

    def __init__(self):
        self.last_command = ""
        self.last_app = ""
        self.last_song = ""
        self.last_platform = "youtube"
        self.last_browser = "chrome"
        # Usage tracking for Rate Limiting
        self.daily_requests = 0
        self.daily_tokens = 0
        self.last_reset_date = datetime.now().strftime("%Y-%m-%d")
        # NEW: Behavior tracking
        self.day_start_time = ""
        self.day_end_time = ""
        self.last_active_date = ""
        self.base_start_time = "14:00"
        self.base_sleep_time = "00:00"
        self.music_preferences = {}
        self.browser_usage = {}
        self.app_usage = {}
        self.command_frequency = {}
        self.load_memory()

    def load_memory(self):
        """# NEW: Loads memory from JSON file or creates default."""
        try:
            if os.path.exists(self.MEMORY_FILE):
                with open(self.MEMORY_FILE, 'r') as f:
                    data = json.load(f)
                    self.last_command = data.get("last_command", "")
                    self.last_app = data.get("last_app", "")
                    self.last_song = data.get("last_song", "")
                    self.last_platform = data.get("last_platform", "youtube")
                    self.last_browser = data.get("last_browser", "chrome")
                    self.daily_requests = data.get("daily_requests", 0)
                    self.daily_tokens = data.get("daily_tokens", 0)
                    self.last_reset_date = data.get("last_reset_date", datetime.now().strftime("%Y-%m-%d"))
                    self.is_playing = True # NEW: Track intended playback state
                    # NEW: Behavior tracking
                    self.day_start_time = data.get("day_start_time", "")
                    self.day_end_time = data.get("day_end_time", "")
                    self.last_active_date = data.get("last_active_date", "")
                    self.base_start_time = data.get("base_start_time", "14:00")
                    self.base_sleep_time = data.get("base_sleep_time", "00:00")
                    self.music_preferences = data.get("music_preferences", {})
                    self.browser_usage = data.get("browser_usage", {})
                    self.app_usage = data.get("app_usage", {})
                    self.command_frequency = data.get("command_frequency", {})
            else:
                self.save_memory() 
        except Exception as e:
            logging.error(f"Memory load failed (Resetting): {e}")
            self.save_memory()

    def save_memory(self):
        """# NEW: Saves current memory to JSON file."""
        try:
            data = {
                "last_command": self.last_command,
                "last_app": self.last_app,
                "last_song": self.last_song,
                "last_platform": self.last_platform,
                "last_browser": self.last_browser,
                "daily_requests": self.daily_requests,
                "daily_tokens": self.daily_tokens,
                "last_reset_date": self.last_reset_date,
                # NEW: Behavior tracking
                "day_start_time": self.day_start_time,
                "day_end_time": self.day_end_time,
                "last_active_date": self.last_active_date,
                "base_start_time": self.base_start_time,
                "base_sleep_time": self.base_sleep_time,
                "music_preferences": self.music_preferences,
                "browser_usage": self.browser_usage,
                "app_usage": self.app_usage,
                "command_frequency": self.command_frequency
            }
            with open(self.MEMORY_FILE, 'w') as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            logging.error(f"Memory save failed: {e}")

# # NEW: Logging System
class JarvisLogger:
    """# NEW: Handles usage tracking for adaptation."""
    LOG_FILE = "logs.json"

    @staticmethod
    def log_action(data: dict):
        """# NEW: Appends a log entry to logs.json."""
        try:
            logs = []
            if os.path.exists(JarvisLogger.LOG_FILE):
                with open(JarvisLogger.LOG_FILE, 'r') as f:
                    try:
                        logs = json.load(f)
                        if not isinstance(logs, list): logs = []
                    except: logs = []
            
            data["timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            logs.append(data)
            
            # Keep logs manageable (last 100 entries)
            if len(logs) > 100: logs = logs[-100:]
            
            with open(JarvisLogger.LOG_FILE, 'w') as f:
                json.dump(logs, f, indent=4)
        except Exception as e:
            logging.debug(f"Logging failed: {e}")

# # NEW: Basic Learning System
class JarvisLearner:
    """# NEW: Simple rule-based learning to improve JARVIS defaults."""
    
    @staticmethod
    def update_preferences_from_logs(memory: JarvisMemory):
        """# NEW: Analyzes logs to detect usage patterns and update memory preferences."""
        try:
            if not os.path.exists(JarvisLogger.LOG_FILE): return
            
            with open(JarvisLogger.LOG_FILE, 'r') as f:
                logs = json.load(f)
            
            if len(logs) < 5: return # Need some history

            # Rule 1: Consecutive Browser Usage (5+ times)
            last_browsers = [log.get("browser") for log in logs[-5:] if log.get("browser")]
            if len(last_browsers) == 5 and len(set(last_browsers)) == 1:
                new_pref = last_browsers[0]
                if memory.last_browser != new_pref:
                    jarvis_say(f"Learning: Setting preferred browser to {new_pref.capitalize()}", Colors.YELLOW)
                    memory.last_browser = new_pref
                    memory.save_memory()

            # Rule 2: Most Used Platform (Frequency based)
            platforms = [log.get("platform") for log in logs if log.get("platform")]
            if platforms:
                from collections import Counter
                most_common = Counter(platforms).most_common(1)[0][0]
                if memory.last_platform != most_common:
                    jarvis_say(f"Learning: Adapting preferred platform to {most_common.capitalize()}", Colors.YELLOW)
                    memory.last_platform = most_common
                    memory.save_memory()
                    
        except Exception as e:
            logging.debug(f"Learning failed: {e}")


# # NEW: Behavior & Habit Tracking Module
class BehaviorTracker:
    """# NEW: Tracks user behavior patterns and provides contextual responses."""
    
    # Logout phrases for end-of-day detection
    LOGOUT_PHRASES = [
        "logging out for the day",
        "log out for the day",
        "goodnight jarvis",
        "good night jarvis",
        "shutting down for the day",
        "goodbye for the day",
        "see you tomorrow"
    ]
    
    @staticmethod
    def get_today_date() -> str:
        """Get current date in YYYY-MM-DD format."""
        return datetime.now().strftime("%Y-%m-%d")
    
    @staticmethod
    def format_time_now() -> str:
        """Get current time in HH:MM format."""
        return datetime.now().strftime("%H:%M")
    
    @staticmethod
    def time_to_minutes(time_str: str) -> int:
        """Convert 'HH:MM' string to total minutes from midnight."""
        try:
            h, m = map(int, time_str.split(":"))
            return h * 60 + m
        except:
            return 0
    
    @staticmethod
    def current_time_in_minutes() -> int:
        """Get current time as minutes from midnight."""
        now = datetime.now()
        return now.hour * 60 + now.minute
    
    @staticmethod
    def is_logout_command(user_input: str) -> bool:
        """Check if user input is a logout phrase."""
        return any(phrase in user_input.lower() for phrase in BehaviorTracker.LOGOUT_PHRASES)
    
    @staticmethod
    def handle_daily_start(memory: JarvisMemory):
        """Handle first launch of the day - analyze start time and show insights."""
        today = BehaviorTracker.get_today_date()
        
        # Check if already logged today
        if memory.last_active_date == today:
            return  # Not first launch - do nothing
        
        # First launch of the day
        memory.day_start_time = BehaviorTracker.format_time_now()
        memory.last_active_date = today
        memory.day_end_time = ""  # Reset previous day's end time
        memory.save_memory()
        
        # Analyze start time
        BehaviorTracker.start_time_analysis(memory)
        
        # Show daily insight
        BehaviorTracker.daily_insight(memory)
    
    @staticmethod
    def start_time_analysis(memory: JarvisMemory):
        """Analyze if user started early, late, or on time."""
        base = BehaviorTracker.time_to_minutes(memory.base_start_time)
        now = BehaviorTracker.current_time_in_minutes()
        diff = now - base  # positive = late, negative = early
        
        lower_bound = base - 60  # 1 hour early
        upper_bound = base + 60  # 1 hour late
        
        if now < lower_bound:
            jarvis_say("Boss, you're too early. The system wasn't expecting you yet.", Colors.YELLOW)
        elif now > upper_bound:
            jarvis_say("Boss, you're too late. Quite a delayed entrance.", Colors.YELLOW)
        elif diff < 0:
            jarvis_say(f"You are {abs(diff)} minutes early today, Sir. Punctual, almost.", Colors.CYAN)
        elif diff > 0:
            jarvis_say(f"You are {diff} minutes late today, Sir. Noted.", Colors.CYAN)
        else:
            jarvis_say("Right on time, Sir. That's new.", Colors.GREEN)
    
    @staticmethod
    def handle_daily_end(memory: JarvisMemory):
        """Handle end-of-day logout - analyze sleep time."""
        today = BehaviorTracker.get_today_date()
        
        # Prevent overwriting if already logged out today
        if memory.day_end_time and memory.last_active_date == today:
            jarvis_say("Already logged your exit for today, Sir.", Colors.YELLOW)
            return
        
        memory.day_end_time = BehaviorTracker.format_time_now()
        memory.save_memory()
        
        # Analyze sleep time
        BehaviorTracker.sleep_time_analysis(memory)
    
    @staticmethod
    def sleep_time_analysis(memory: JarvisMemory):
        """Analyze if user is logging out early, late, or on time."""
        base = BehaviorTracker.time_to_minutes(memory.base_sleep_time)
        now = BehaviorTracker.current_time_in_minutes()
        
        # Handle midnight crossover (treat times before 6 AM as "past midnight")
        if now < 360:  # before 6:00 AM
            now_adjusted = now + 1440  # treat as next-day minutes
        else:
            now_adjusted = now
        
        base_adjusted = base if base >= 360 else base + 1440
        
        diff = now_adjusted - base_adjusted  # positive = late, negative = early
        
        if now_adjusted >= base_adjusted + 30:  # 30+ minutes late
            jarvis_say(f"Boss, it is very late. You are {diff} minutes past your sleep time. You should rest now.", Colors.RED)
        elif diff > 0:
            jarvis_say(f"You are {diff} minutes late for sleep, Sir. Don't make a habit of it.", Colors.YELLOW)
        elif diff < 0:
            jarvis_say(f"You are {abs(diff)} minutes early for sleep, Sir. Unusual.", Colors.CYAN)
        else:
            jarvis_say("Right on schedule for sleep, Sir.", Colors.GREEN)
    
    @staticmethod
    def track_song(memory: JarvisMemory, song_name: str):
        """Track song play count."""
        memory.music_preferences[song_name] = memory.music_preferences.get(song_name, 0) + 1
        memory.save_memory()
    
    @staticmethod
    def track_browser(memory: JarvisMemory, browser_name: str):
        """Track browser usage count."""
        memory.browser_usage[browser_name] = memory.browser_usage.get(browser_name, 0) + 1
        memory.save_memory()
    
    @staticmethod
    def track_app(memory: JarvisMemory, app_name: str):
        """Track app usage count."""
        memory.app_usage[app_name] = memory.app_usage.get(app_name, 0) + 1
        memory.save_memory()
    
    @staticmethod
    def track_command(memory: JarvisMemory, command: str):
        """Track command frequency."""
        memory.command_frequency[command] = memory.command_frequency.get(command, 0) + 1
        memory.save_memory()
    
    @staticmethod
    def get_favourite_song(memory: JarvisMemory) -> Optional[str]:
        """Get most played song."""
        if not memory.music_preferences:
            return None
        return max(memory.music_preferences, key=memory.music_preferences.get)
    
    @staticmethod
    def get_preferred_browser(memory: JarvisMemory) -> Optional[str]:
        """Get most used browser."""
        if not memory.browser_usage:
            return None
        return max(memory.browser_usage, key=memory.browser_usage.get)
    
    @staticmethod
    def music_response(memory: JarvisMemory, song_name: str) -> str:
        """Generate contextual response for music playback."""
        favourite = BehaviorTracker.get_favourite_song(memory)
        if favourite and song_name.lower() == favourite.lower():
            return f"Playing your favourite, '{song_name}'. Good choice, Sir."
        return f"Playing '{song_name}', Sir."
    
    @staticmethod
    def browser_response(memory: JarvisMemory, browser: str) -> str:
        """Generate contextual response for browser opening."""
        preferred = BehaviorTracker.get_preferred_browser(memory)
        if preferred and browser.lower() == preferred.lower():
            return f"Opening {browser.capitalize()} — your preferred browser, Sir."
        return f"Opening {browser.capitalize()}, Sir."
    
    @staticmethod
    def daily_insight(memory: JarvisMemory):
        """Show daily insight on first launch."""
        favourite_song = BehaviorTracker.get_favourite_song(memory)
        preferred_browser = BehaviorTracker.get_preferred_browser(memory)
        song_count = sum(memory.music_preferences.values())
        
        insights = []
        
        if preferred_browser:
            insights.append(f"you primarily use {preferred_browser.capitalize()}")
        if song_count > 0:
            insights.append(f"you've played {song_count} songs in total")
        if favourite_song:
            insights.append(f"'{favourite_song}' is your most played track")
        
        if insights:
            summary = ", ".join(insights)
            jarvis_say(f"For context, Sir — {summary}.", Colors.CYAN)
    
    @staticmethod
    def late_night_check(memory: JarvisMemory):
        """Check if user is still active past midnight and warn them."""
        now = BehaviorTracker.current_time_in_minutes()
        
        # After 00:30 (30 mins past midnight) and before 06:00
        if 30 <= now <= 360:
            end_already_logged = bool(memory.day_end_time)
            if not end_already_logged:
                jarvis_say("Boss, it's past midnight and you're still here. You should sleep.", Colors.RED)


# Context classes removed per user request

# # NEW: Rate Limiting System
class RateLimiter:
    """Tracks and enforces Groq Free Plan limits (RPM-30, RPD-1k, TPM-12k, TPD-100k)."""
    
    def __init__(self, memory: JarvisMemory):
        self.memory = memory
        self.minute_requests = [] # List of (timestamp)
        self.minute_tokens = [] # List of (timestamp, token_count)
        
    def check_limit(self, estimated_tokens: int = 500) -> Tuple[bool, str]:
        now = time.time()
        today = datetime.now().strftime("%Y-%m-%d")
        
        # Reset daily counts if it's a new day
        if self.memory.last_reset_date != today:
            self.memory.daily_requests = 0
            self.memory.daily_tokens = 0
            self.memory.last_reset_date = today
            self.memory.save_memory()

        # Clean old minute entries
        self.minute_requests = [t for t in self.minute_requests if now - t < 60]
        self.minute_tokens = [t for t in self.minute_tokens if now - t[0] < 60]
        
        # 1. RPM Check (30)
        if len(self.minute_requests) >= 30:
            return False, "RPM Limit reached (30 requests/min)."
            
        # 2. TPM Check (12k)
        current_minute_tokens = sum(t[1] for t in self.minute_tokens)
        if current_minute_tokens + estimated_tokens > 12000:
            return False, f"TPM Limit reached ({current_minute_tokens}/12k tokens/min)."
            
        # 3. RPD Check (1k)
        if self.memory.daily_requests >= 1000:
            return False, "RPD Limit reached (1k requests/day)."
            
        # 4. TPD Check (100k)
        if self.memory.daily_tokens >= 100000:
            return False, "TPD Limit reached (100k tokens/day)."
            
        return True, ""

    def record_usage(self, token_count: int):
        now = time.time()
        self.minute_requests.append(now)
        self.minute_tokens.append((now, token_count))
        
        self.memory.daily_requests += 1
        self.memory.daily_tokens += token_count
        self.memory.save_memory()

# # NEW: Grok AI Intent Router
class IntentRouter:
    """Uses Grok AI (xAI) to analyze user input and extract intent/entities."""
    
    # OLLAMA_URL = "http://localhost:11434/api/generate" # Legacy TinyLlama
    XAI_ENDPOINT = "https://api.x.ai/v1/chat/completions"
    
    @staticmethod
    def _get_ai_config():
        """# NEW: Auto-detects if using Grok (xAI) or Groq based on key prefix."""
        api_key = os.getenv("XAI_API_KEY")
        if not api_key:
            return None, None, None
            
        if api_key.startswith("gsk_"):
            # It's a Groq key
            return api_key, "https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile"
        else:
            # Assume it's a Grok (xAI) key
            return api_key, "https://api.x.ai/v1/chat/completions", "grok-beta"

    @staticmethod
    def _ollama_fallback(text: str, is_intent: bool = True):
        """# NEW: Fallback to local Ollama if Groq/Grok limits reached."""
        try:
            jarvis_say("Local engine (Ollama) engaged...", Colors.YELLOW)
            url = "http://localhost:11434/api/generate"
            
            if is_intent:
                prompt = f"""
                [INST] You are an Intent Router for a JARVIS assistant. 
                Analyze the input and return ONLY a JSON object. 
                Types: "command", "chat".
                Intents: "open_app", "play_song", "media_control", "system_action", "get_system_info", "get_weather", "none".
                Entities: app, song, platform, browser, info_type, location.
                Input: "{text}"
                Output: [/INST]
                """
                res = requests.post(url, json={"model": "tinyllama", "prompt": prompt, "stream": False}, timeout=10)
                if res.status_code == 200:
                    result = res.json().get("response", "").strip()
                    start = result.find("{")
                    end = result.rfind("}") + 1
                    if start != -1 and end != 0:
                        return json.loads(result[start:end])
            else:
                res = requests.post(url, json={"model": "tinyllama", "prompt": f"Respond very concisely to: {text}", "stream": False}, timeout=15)
                if res.status_code == 200:
                    return res.json().get("response", "").strip()
                    
        except Exception as e:
            logging.debug(f"Ollama fallback failed: {e}")
        
        return {"type": "fallback", "confidence": 0} if is_intent else "Local engine also unavailable, Sir."

    @staticmethod
    def route(text: str) -> Dict:
        """Sends input to AI and returns a structured JSON response."""
        # Use global rate limiter if available
        global_limiter = getattr(sys.modules[__name__], 'rate_limiter', None)
        if global_limiter:
            # Rough estimation: 1 word ~ 1.3 tokens
            estimated = int(len(text.split()) * 1.5) + 200 # + system prompt
            allowed, msg = global_limiter.check_limit(estimated)
            if not allowed:
                logging.warning(f"Rate Limiter: {msg}")
                return IntentRouter._ollama_fallback(text, is_intent=True)

        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            logging.error("AI API Key missing in .env")
            return {"type": "fallback", "confidence": 0}

        prompt = f"""
        Analyze the input and return ONLY a JSON object. 
        Types: "command", "chat".
        Intents: "open_app", "play_song", "media_control", "system_action", "get_system_info", "get_weather", "none".
        Entities: app, song, platform (youtube/spotify), browser (chrome/brave/edge), info_type, location.

        Input: "play amplifier on brave"
        Output: {{"type": "command", "intent": "play_song", "entities": {{"song": "amplifier", "platform": "youtube", "browser": "brave"}}, "confidence": 98}}

        Input: "what's the weather in ahmedabad"
        Output: {{"type": "command", "intent": "get_weather", "entities": {{"location": "ahmedabad"}}, "confidence": 100}}

        Input: "what time is it"
        Output: {{"type": "command", "intent": "get_system_info", "entities": {{"info_type": "time"}}, "confidence": 100}}

        Input: "{text}"
        Output:
        """
        
        try:
            # # UPDATED: Dynamic AI Routing
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "You are an Intent Router for a JARVIS assistant. Return ONLY valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0
            }
            
            response = requests.post(endpoint, headers=headers, json=payload, timeout=10)
            
            if response.status_code == 200:
                res_json = response.json()
                # Record usage
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                result = res_json['choices'][0]['message']['content'].strip()
                # Extract JSON if model adds extra text
                start = result.find("{")
                end = result.rfind("}") + 1
                if start != -1 and end != 0:
                    return json.loads(result[start:end])
            elif response.status_code == 429:
                return IntentRouter._ollama_fallback(text, is_intent=True)
            else:
                logging.error(f"AI API Error ({response.status_code}): {response.text}")
        except Exception as e:
            logging.debug(f"AI routing failed: {e}")
            
        return {"type": "fallback", "confidence": 0}

# # NEW: Real-Time Search & News System
class SearchManager:
    """# NEW: Fetches real-time search results and news, integrates with AI responses."""
    
    # Search detection keywords
    SEARCH_KEYWORDS = [
        "news", "latest", "current", "what's going on", "what is going on",
        "happening", "updates", "recent", "today", "situation", "events",
        "search", "find", "look up", "tell me about"
    ]
    
    @staticmethod
    def is_search_query(text: str) -> bool:
        """Check if user query is asking for real-time information."""
        text_lower = text.lower()
        return any(keyword in text_lower for keyword in SearchManager.SEARCH_KEYWORDS)
    
    @staticmethod
    def search_google(query: str, num_results: int = 5) -> list:
        """Search Google using Serper API."""
        try:
            api_key = os.getenv("SERPER_API_KEY")
            if not api_key:
                logging.warning("SERPER_API_KEY not found in .env file")
                return []
            
            url = "https://google.serper.dev/search"
            payload = {
                "q": query,
                "num": num_results
            }
            headers = {
                "X-API-KEY": api_key,
                "Content-Type": "application/json"
            }
            
            response = requests.post(url, json=payload, headers=headers, timeout=10)
            
            if response.status_code != 200:
                logging.error(f"Serper API error ({response.status_code}): {response.text}")
                return []
            
            data = response.json()
            results = data.get("organic", [])
            
            return results
            
        except Exception as e:
            logging.error(f"Google search failed: {e}")
            return []
    
    @staticmethod
    def extract_content(url: str, max_paragraphs: int = 5) -> str:
        """Extract text content from a webpage."""
        try:
            from bs4 import BeautifulSoup
            
            response = requests.get(url, timeout=5, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            })
            
            if response.status_code != 200:
                return ""
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Get text from paragraphs
            paragraphs = [p.get_text().strip() for p in soup.find_all("p") if p.get_text().strip()]
            
            # Limit content size
            content = " ".join(paragraphs[:max_paragraphs])
            
            # Truncate if too long
            if len(content) > 1000:
                content = content[:1000] + "..."
            
            return content
            
        except Exception as e:
            logging.debug(f"Content extraction failed for {url}: {e}")
            return ""
    
    @staticmethod
    def build_search_context(results: list, extract_content: bool = True) -> str:
        """Build context from search results."""
        if not results:
            return None
        
        context = "Real-time web search results:\n\n"
        
        for i, result in enumerate(results[:3], 1):  # Top 3 results
            title = result.get("title", "No title")
            snippet = result.get("snippet", "")
            link = result.get("link", "")
            
            context += f"{i}. {title}\n"
            if snippet:
                context += f"   Summary: {snippet}\n"
            
            # Extract content from page (optional, can be slow)
            if extract_content and link:
                content = SearchManager.extract_content(link)
                if content:
                    context += f"   Content: {content}\n"
            
            context += "\n"
        
        return context
    
    @staticmethod
    def fetch_news(query: str, max_articles: int = 5) -> str:
        """Fetch latest news from NewsAPI (fallback)."""
        try:
            api_key = os.getenv("NEWS_API_KEY")
            if not api_key:
                return None
            
            # Clean query
            query_clean = query.lower()
            for keyword in SearchManager.SEARCH_KEYWORDS:
                query_clean = query_clean.replace(keyword, "")
            query_clean = query_clean.strip()
            
            if not query_clean:
                return None
            
            url = f"https://newsapi.org/v2/everything"
            params = {
                "q": query_clean,
                "sortBy": "publishedAt",
                "language": "en",
                "apiKey": api_key,
                "pageSize": max_articles
            }
            
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code != 200:
                return None
            
            data = response.json()
            articles = data.get("articles", [])
            
            if not articles:
                return None
            
            news_text = "Latest news articles:\n\n"
            for i, article in enumerate(articles[:max_articles], 1):
                title = article.get("title", "No title")
                source = article.get("source", {}).get("name", "Unknown")
                description = article.get("description", "")
                
                news_text += f"{i}. {title}\n"
                news_text += f"   Source: {source}\n"
                if description:
                    news_text += f"   {description}\n"
                news_text += "\n"
            
            return news_text
            
        except Exception as e:
            logging.debug(f"News fetch failed: {e}")
            return None
    
    @staticmethod
    def fetch_realtime_info(query: str) -> str:
        """Fetch real-time information using Serper (primary) and NewsAPI (fallback)."""
        # Try Serper first (Google search)
        search_results = SearchManager.search_google(query)
        if search_results:
            context = SearchManager.build_search_context(search_results, extract_content=False)
            if context:
                return context
        
        # Fallback to NewsAPI
        news_context = SearchManager.fetch_news(query)
        if news_context:
            return news_context
        
        return None
    
    @staticmethod
    def generate_search_response(query: str, context: str) -> str:
        """Generate AI response with search context."""
        global_limiter = getattr(sys.modules[__name__], 'rate_limiter', None)
        if global_limiter:
            estimated = int(len(query.split()) * 1.5) + int(len(context.split()) * 1.5) + 200
            allowed, msg = global_limiter.check_limit(estimated)
            if not allowed:
                return "Rate limit reached. Here's what I found:\n\n" + context

        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            return "My apologies, Sir, but the AI API key is missing."

        try:
            system_prompt = """You are JARVIS, a helpful, professional AI assistant.
You have access to real-time web search data. Use the provided information to answer the user's question.
Be conversational and natural. Do not mention knowledge cutoffs or limitations.
Summarize the information clearly and provide intelligent insights.
Answer as if you have direct access to current information."""

            user_prompt = f"""{context}

User question: {query}

Instructions:
- Answer clearly using the real-time data above
- Summarize intelligently
- Be conversational and natural
- Do NOT mention knowledge cutoffs or data limitations"""

            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": 0.7
            }
            
            response = requests.post(endpoint, headers=headers, json=payload, timeout=20)
            
            if response.status_code == 200:
                res_json = response.json()
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                full_res = res_json['choices'][0]['message']['content'].strip()
                if full_res.startswith("JARVIS:"):
                    full_res = full_res.replace("JARVIS:", "", 1).strip()
                return full_res
            elif response.status_code == 429:
                return "Rate limit reached. Here's what I found:\n\n" + context
            else:
                logging.error(f"AI API Error ({response.status_code}): {response.text}")
                return "Couldn't process the information, Sir. Here's what I found:\n\n" + context
                
        except Exception as e:
            logging.error(f"Search AI generation failed: {e}")
            return "Couldn't process the information, Sir. Here's what I found:\n\n" + context
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": 0.7
            }
            
            response = requests.post(endpoint, headers=headers, json=payload, timeout=20)
            
            if response.status_code == 200:
                res_json = response.json()
                # Record usage
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                full_res = res_json['choices'][0]['message']['content'].strip()
                if full_res.startswith("JARVIS:"):
                    full_res = full_res.replace("JARVIS:", "", 1).strip()
                return full_res
            elif response.status_code == 429:
                return "Rate limit reached. Here's what I found:\n\n" + news_context
            else:
                logging.error(f"AI API Error ({response.status_code}): {response.text}")
                return "Couldn't process the news, Sir. Here's what I found:\n\n" + news_context
                
        except Exception as e:
            logging.error(f"News AI generation failed: {e}")
            return "Couldn't process the news, Sir. Here's what I found:\n\n" + news_context

class ChatManager:
    """# UPDATED: Handles conversational logic with AI Generation."""
    
    @staticmethod
    def get_fast_response(text: str) -> Optional[str]:
        """# NEW: Instant response for simple greetings/status without AI."""
        text = text.lower().strip()
        
        intent_map = {
            "greeting": (["hi", "hello", "hey", "greetings"], ["Hello! How can I help you today?", "Greetings!", "At your service, Sir."]),
            "status": (["how are you", "status"], ["I'm functioning at 100% capacity.", "All systems nominal.", "Optimized and ready."]),
            "help": (["help", "what can you do"], ["I can play songs, open apps, and control your system."])
        }
        
        for intent, (keywords, res_list) in intent_map.items():
            is_match = False
            for kw in keywords:
                # Matches if exactly the keyword OR keyword + short tail (e.g. "hello jarvis")
                if text == kw or (text.startswith(kw) and len(text.split()) <= 3):
                    is_match = True
                    break
            
            if is_match:
                import random
                return random.choice(res_list)
        return None

    @staticmethod
    def get_response(text: str, context: str) -> str:
        # 1. Try fast path first
        fast_res = ChatManager.get_fast_response(text)
        if fast_res: return fast_res
        
        # 2. Check if it's a search/news query
        if SearchManager.is_search_query(text):
            jarvis_say("Searching the web, Sir...", Colors.CYAN)
            search_context = SearchManager.fetch_realtime_info(text)
            
            if search_context:
                return SearchManager.generate_search_response(text, search_context)
            else:
                # No results found, fall back to regular AI
                jarvis_say("Couldn't find recent information, Sir. Here's what I know...", Colors.YELLOW)
        
        # 3. AI Fallback
        return ChatManager.generate_ai_response(text)

    @staticmethod
    def generate_ai_response(text: str) -> str:
        """# NEW: Uses detected AI provider to generate a response."""
        global_limiter = getattr(sys.modules[__name__], 'rate_limiter', None)
        if global_limiter:
            estimated = int(len(text.split()) * 1.5) + 100
            allowed, msg = global_limiter.check_limit(estimated)
            if not allowed:
                return IntentRouter._ollama_fallback(text, is_intent=False)

        api_key, endpoint, model = IntentRouter._get_ai_config()
        if not api_key:
            return "My apologies, Sir, but the AI API key is missing."

        try:
            # # UPDATED: Dynamic AI Generation
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "You are JARVIS, a helpful, professional AI assistant. Respond concisely."},
                    {"role": "user", "content": text}
                ],
                "temperature": 0.7
            }
            
            response = requests.post(endpoint, headers=headers, json=payload, timeout=15)
            
            if response.status_code == 200:
                res_json = response.json()
                # Record usage
                if global_limiter:
                    usage = res_json.get("usage", {})
                    global_limiter.record_usage(usage.get("total_tokens", 100))

                full_res = res_json['choices'][0]['message']['content'].strip()
                if full_res.startswith("JARVIS:"):
                    full_res = full_res.replace("JARVIS:", "", 1).strip()
                return full_res
            elif response.status_code == 429:
                return IntentRouter._ollama_fallback(text, is_intent=False)
            else:
                logging.error(f"AI API Error ({response.status_code}): {response.text}")
        except Exception as e:
            logging.debug(f"AI Generation failed: {e}")
        return "I'm online, but my brain (AI) is having trouble connecting. Check your API key or endpoint."


# # NEW: Voice Input System
class VoiceManager:
    """# NEW: Handles Speech-to-Text with manual confirmation."""
    
    @staticmethod
    def capture_voice_input() -> Optional[str]:
        """# NEW: Captures audio and converts to text without auto-execution."""
        try:
            import speech_recognition as sr
        except ImportError:
            jarvis_say("Speech recognition library not found. Please run: pip install SpeechRecognition PyAudio", Colors.RED)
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

class MediaSearcher:
    """Handles searching and playing media with Auto-Play capability."""
    
    @staticmethod
    def play_song(query: str, platform: str = "youtube", browser_exec: str = None):
        """# UPDATED: Searches and plays a song with True Tab Reuse (No new tabs)."""
        # # NEW: Detect 'new tab' request
        query_lower = query.lower()
        force_new = any(kw in query_lower for kw in ["new tab", "another tab", "fresh tab", "new window"])
        
        # 1. Clean Query: Remove browser, platform and control keywords
        clean_query = query_lower
        browsers = ["brave", "chrome", "edge", "msedge"]
        platforms = ["youtube", "spotify"]
        modifiers = ["on", "in", "using", "with"]
        new_tab_keywords = ["new tab", "another tab", "fresh tab", "new window"]
        
        for kw in new_tab_keywords:
            clean_query = clean_query.replace(kw, "")

        for b in browsers:
            for m in modifiers:
                clean_query = clean_query.replace(f"{m} {b}", "")
            clean_query = clean_query.replace(b, "")
            
        for p in platforms:
            for m in modifiers:
                clean_query = clean_query.replace(f"{m} {p}", "")
            clean_query = clean_query.replace(p, "")
            
        clean_query = clean_query.strip()
        query_encoded = clean_query.replace(" ", "+")

        # 2. Generate Target URL (Determine direct video or search)
        target_url = ""
        if "spotify" in platform.lower():
            target_url = f"https://open.spotify.com/search/{query_encoded}"
        else:
            try:
                from youtubesearchpython import VideosSearch
                search = VideosSearch(clean_query, limit=1)
                result = search.result()
                if result and result.get('result'):
                    target_url = result['result'][0]['link']
                    if "watch?v=" in target_url:
                        target_url += "&autoplay=1"
                else:
                    target_url = f"https://www.youtube.com/results?search_query={query_encoded}"
            except:
                target_url = f"https://www.youtube.com/results?search_query={query_encoded}"
        
        # 3. Smart Tab Reuse Logic
        found, hwnd, media_type = SystemActions.find_media_window()
        
        if found and not force_new:
            jarvis_say(f"Reusing existing {media_type.capitalize()} session, Sir.", Colors.CYAN)
            if SystemActions.focus_app(media_type):
                time.sleep(0.6) # Wait for window to stabilize
                
                # Special Case: Spotify Desktop App (doesn't have an address bar)
                is_spotify_app = False
                try:
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    if "spotify.exe" in psutil.Process(pid).name().lower():
                        is_spotify_app = True
                except: pass

                if is_spotify_app:
                    # Use Spotify URI protocol for instant app reuse
                    os.startfile(f"spotify:search:{query_encoded}")
                    return
                else:
                    # Browser-based Tab Reuse (Brave/Chrome/Edge)
                    # # NEW: Use Address Bar injection to update the EXISTING tab
                    # This avoids opening any new tabs as per user request
                    pyautogui.hotkey('ctrl', 'l') # Focus Address Bar
                    time.sleep(0.2)
                    pyautogui.write(target_url) # Type URL directly
                    pyautogui.press('enter')
                    return
        
        # 4. Fallback: Open in new tab
        if force_new:
            jarvis_say("Opening in new tab, Sir.", Colors.CYAN)

        browser_app = SystemActions.BROWSERS.get(browser_exec, browser_exec) if browser_exec else "default browser"
        logging.info(f"Executing '{clean_query}' on {platform.upper()} using {browser_app}")
        SystemActions.open_url(target_url, browser_exec, force_new=force_new)

class SystemActions:
    """Enhanced system commands with robust local detection."""
    
    BROWSERS = {"chrome": "chrome.exe", "brave": "brave.exe", "edge": "msedge.exe"}
    _app_cache = {} # NEW: Cache to remember app locations

    @staticmethod
    def find_media_window() -> Tuple[bool, Optional[int], str]:
        """# NEW: Scans open windows specifically for YouTube or Spotify."""
        result = [False, None, ""] # found, hwnd, type
        
        def callback(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd): return
            title = win32gui.GetWindowText(hwnd).lower()
            if "youtube" in title:
                result[0], result[1], result[2] = True, hwnd, "youtube"
            elif "spotify" in title:
                result[0], result[1], result[2] = True, hwnd, "spotify"
        
        win32gui.EnumWindows(callback, None)
        return tuple(result)

    @staticmethod
    def is_media_active() -> bool:
        """# UPDATED: Detects if any media-related window is active or app is running."""
        # 1. Check for core media platforms using the new helper
        found, _, _ = SystemActions.find_media_window()
        if found: return True

        # 2. Check other common media window titles
        found_other = [False]
        def callback(hwnd, _):
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd).lower()
                if any(m in title for m in ["music", "video", "playing", "vlc", "netflix"]):
                    found_other[0] = True
        win32gui.EnumWindows(callback, None)
        if found_other[0]: return True
        
        # 3. Check for Spotify process (often runs in tray)
        try:
            for proc in psutil.process_iter(['name']):
                if proc.info['name'] == 'Spotify.exe':
                    return True
        except: pass
        return False

    @staticmethod
    def open_url(url: str, browser_name: str = None, force_new: bool = False):
        """# UPDATED: Opens URL with optional new tab enforcement."""
        if browser_name and browser_name in SystemActions.BROWSERS:
            path = SystemActions._find_local_path(SystemActions.BROWSERS[browser_name])
            if path:
                # Chromium based browsers usually open in new tab by default if already running.
                cmd = [path, "--autoplay-policy=no-user-gesture-required", url]
                subprocess.Popen(cmd)
                return
        
        # Fallback to webbrowser
        # new=2: open in new tab if possible. new=0: same window if possible.
        webbrowser.open(url, new=2 if force_new else 0)

    @staticmethod
    def _find_local_path(executable: str) -> Optional[str]:
        """# UPDATED: Smart Search - Priority -> Cache -> PATH -> Targeted Scan."""
        exec_lower = executable.lower()
        
        # 1. Check Cache (Instant)
        if exec_lower in SystemActions._app_cache:
            return SystemActions._app_cache[exec_lower]

        # 2. Check Priority Paths
        user_home = os.environ.get("USERPROFILE", "")
        priority_paths = [
            os.path.join(user_home, r"AppData\Local\Programs\Microsoft VS Code\Code.exe"),
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        ]
        for p in priority_paths:
            if exec_lower in p.lower() and os.path.exists(p):
                SystemActions._app_cache[exec_lower] = p
                return p

        # 3. Check PATH
        path = shutil.which(executable)
        if path:
            SystemActions._app_cache[exec_lower] = path
            return path

        # 4. Targeted Scan (Smarter & Faster than os.walk)
        common_dirs = [
            os.environ.get("ProgramFiles", "C:\\Program Files"),
            os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"),
            os.path.join(os.environ.get("LocalAppData", ""), "Programs")
        ]
        
        for base in common_dirs:
            if not os.path.exists(base): continue
            try:
                # Look into each app's main folder
                for item in os.listdir(base):
                    item_path = os.path.join(base, item)
                    if os.path.isdir(item_path):
                        # Check root of app folder and common subfolders
                        for sub in ["", "bin", "Application", "browser"]:
                            search_dir = os.path.join(item_path, sub)
                            if not os.path.exists(search_dir): continue
                            
                            # Check for the exe in this specific directory
                            potential_path = os.path.join(search_dir, executable)
                            if os.path.exists(potential_path):
                                SystemActions._app_cache[exec_lower] = potential_path
                                return potential_path
            except: continue
            
        return None

    @staticmethod
    def get_startup_greeting() -> str:
        """# NEW: Returns a time-aware greeting for initialization."""
        hour = datetime.now().hour
        if 5 <= hour < 12:
            greet = "Good Morning"
        elif 12 <= hour < 17:
            greet = "Good Afternoon"
        else:
            greet = "Good Evening"
        return f"{greet}, Sir. Welcome back."

    @staticmethod
    def get_time_info(info_type: str = "all") -> str:
        """# NEW: Returns accurate local system time or date."""
        now = datetime.now()
        if "time" in info_type.lower():
            return f"The current time is {now.strftime('%I:%M %p')} IST."
        elif "date" in info_type.lower():
            return f"Today is {now.strftime('%A, %B %d, %Y')}."
        else:
            return f"It is currently {now.strftime('%I:%M %p')} on {now.strftime('%A, %B %d, %Y')}."

    @staticmethod
    def get_weather_info(location: str = "Ahmedabad") -> str:
        """# NEW: Fetches live weather info for a location."""
        try:
            # Using wttr.in (Free, no-key weather service)
            # format=%C+%t -> Condition + Temperature
            response = requests.get(f"https://wttr.in/{location}?format=%C+%t", timeout=5)
            if response.status_code == 200:
                weather_data = response.text
                return f"The current weather in {location.capitalize()} is {weather_data}."
        except Exception as e:
            logging.debug(f"Weather fetch failed: {e}")
        return f"I'm sorry, Sir. I couldn't fetch the weather for {location} right now."

    @staticmethod
    def focus_app(target: str) -> bool:
        """# UPDATED: Robust window focusing using Title and Process Name."""
        target = target.lower().strip()
        found = False

        def callback(hwnd, extra):
            nonlocal found
            if not win32gui.IsWindowVisible(hwnd): return
            title = win32gui.GetWindowText(hwnd).lower()
            
            # Check Process Name as well
            proc_name = ""
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                proc_name = psutil.Process(pid).name().lower()
            except: pass

            # Match by title or process name
            if target in title or target in proc_name:
                try:
                    # Windows Focus Stealing Bypass
                    pyautogui.press('alt') 
                    win32gui.ShowWindow(hwnd, 9) # RESTORE
                    win32gui.SetForegroundWindow(hwnd)
                    logging.info(f"Switched to window: {win32gui.GetWindowText(hwnd)}")
                    found = True
                except: pass

        win32gui.EnumWindows(callback, None)
        return found

    # # NEW: Known web app URL map — checked before domain guessing or Google search
    WEB_APPS = {
        # AI tools
        "chatgpt":      "https://chat.openai.com",
        "claude":       "https://claude.ai",
        "gemini":       "https://gemini.google.com",
        "perplexity":   "https://www.perplexity.ai",
        "copilot":      "https://copilot.microsoft.com",
        "grok":         "https://grok.x.ai",
        # Social / messaging
        "instagram":    "https://www.instagram.com",
        "twitter":      "https://twitter.com",
        "x":            "https://x.com",
        "facebook":     "https://www.facebook.com",
        "whatsapp":     "https://web.whatsapp.com",
        "telegram":     "https://web.telegram.org",
        "linkedin":     "https://www.linkedin.com",
        "reddit":       "https://www.reddit.com",
        "discord":      "https://discord.com/app",
        "snapchat":     "https://web.snapchat.com",
        # Google services
        "gmail":        "https://mail.google.com",
        "google drive": "https://drive.google.com",
        "drive":        "https://drive.google.com",
        "google docs":  "https://docs.google.com",
        "docs":         "https://docs.google.com",
        "google sheets":"https://sheets.google.com",
        "sheets":       "https://sheets.google.com",
        "google meet":  "https://meet.google.com",
        "meet":         "https://meet.google.com",
        "google maps":  "https://maps.google.com",
        "maps":         "https://maps.google.com",
        "google photos":"https://photos.google.com",
        "photos":       "https://photos.google.com",
        "google calendar": "https://calendar.google.com",
        "calendar":     "https://calendar.google.com",
        # Media / entertainment
        "youtube":      "https://www.youtube.com",
        "netflix":      "https://www.netflix.com",
        "prime video":  "https://www.primevideo.com",
        "hotstar":      "https://www.hotstar.com",
        "spotify":      "https://open.spotify.com",
        "soundcloud":   "https://soundcloud.com",
        "twitch":       "https://www.twitch.tv",
        # Dev / productivity
        "github":       "https://github.com",
        "gitlab":       "https://gitlab.com",
        "stackoverflow":"https://stackoverflow.com",
        "stack overflow":"https://stackoverflow.com",
        "notion":       "https://www.notion.so",
        "figma":        "https://www.figma.com",
        "trello":       "https://trello.com",
        "jira":         "https://www.atlassian.com/software/jira",
        "vercel":       "https://vercel.com",
        "netlify":      "https://netlify.com",
        "replit":       "https://replit.com",
        "codepen":      "https://codepen.io",
        # Shopping / finance
        "amazon":       "https://www.amazon.in",
        "flipkart":     "https://www.flipkart.com",
        "paytm":        "https://paytm.com",
        "zerodha":      "https://kite.zerodha.com",
        # Misc
        "wikipedia":    "https://www.wikipedia.org",
        "translate":    "https://translate.google.com",
        "canva":        "https://www.canva.com",
        "zoom":         "https://zoom.us",
        "teams":        "https://teams.microsoft.com",
        "outlook":      "https://outlook.live.com",
    }

    @staticmethod
    def is_url(text: str) -> bool:
        """# NEW: Returns True if text looks like a direct URL rather than an app name.

        Accepts:
          - https://github.com/user/repo
          - http://example.com
          - www.instagram.com
          - github.com/user          (dot present, no spaces in domain, has a TLD)

        Rejects:
          - vscode  (no dot)
          - file.txt / setup.exe / doc.pdf  (known file extensions)
          - open brave  (spaces before the dot)
        """
        text = text.strip().lower()

        # Explicit scheme — always a URL
        if text.startswith(("http://", "https://", "www.")):
            return True

        # Must contain a dot to be a URL
        if "." not in text:
            return False

        # Reject known non-URL file extensions
        non_url_exts = (".exe", ".txt", ".pdf", ".docx", ".xlsx", ".zip",
                        ".png", ".jpg", ".jpeg", ".gif", ".mp3", ".mp4",
                        ".py", ".js", ".html", ".css", ".json", ".log")
        if text.endswith(non_url_exts):
            return False

        # Domain part (before any path) must have no spaces
        domain_part = text.split("/")[0]
        if " " in domain_part:
            return False

        # Domain must contain a recognised TLD-like suffix after the dot
        # e.g. "github.com", "google.co.in", "example.org"
        tld = domain_part.rsplit(".", 1)[-1]
        if len(tld) < 2 or not tld.isalpha():
            return False

        return True

    @staticmethod
    def normalize_url(url: str) -> str:
        """# NEW: Ensures a URL has a scheme. Prepends https:// if missing."""
        url = url.strip()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        return url

    @staticmethod
    def open_app(target: str, force_browser: bool = False, browser_name: str = None):
        target = target.strip()           # preserve original casing for URLs
        target_lower = target.lower()

        aliases = {
            "vs code": "Code.exe",
            "vscode": "Code.exe",
            "spotify": "Spotify.exe",
            "brave": "brave.exe",
            "chrome": "chrome.exe",
            "edge": "msedge.exe"
        }
        exec_name = aliases.get(target_lower,
                                target_lower if target_lower.endswith(".exe")
                                else f"{target_lower}.exe")

        # 1. Try local installation first (unchanged behaviour)
        local_path = SystemActions._find_local_path(exec_name)
        if local_path and not force_browser:
            logging.info(f"Executing local path: {local_path}")
            os.startfile(local_path)
            return

        # 2. # NEW: Direct URL detection — open instantly, skip all mapping/guessing
        if SystemActions.is_url(target_lower):
            url = SystemActions.normalize_url(target)
            logging.info(f"Direct URL detected: {url}")
            SystemActions.open_url(url, browser_name)
            return

        # 3. Known web app map
        if target_lower in SystemActions.WEB_APPS:
            url = SystemActions.WEB_APPS[target_lower]
            logging.info(f"Web app map hit: {target_lower} → {url}")
            SystemActions.open_url(url, browser_name)
            return

        # 4. Smart domain guess — try https://<target>.com
        guessed_url = f"https://{target_lower.replace(' ', '')}.com"
        url_to_open = None
        try:
            resp = requests.head(guessed_url, timeout=2, allow_redirects=True)
            if resp.status_code < 400:
                url_to_open = guessed_url
                logging.info(f"Domain guess succeeded: {guessed_url} ({resp.status_code})")
            else:
                logging.info(f"Domain guess returned {resp.status_code} for {guessed_url}, falling back to search.")
        except Exception as e:
            logging.debug(f"Domain guess failed for {guessed_url}: {e}")

        # 5. Final fallback — Google search
        if url_to_open is None:
            url_to_open = f"https://www.google.com/search?q={target_lower.replace(' ', '+')}"
            logging.info(f"Falling back to Google search for: {target_lower}")
            jarvis_say("Could not find a direct site, searching instead, Sir.", Colors.YELLOW)

        SystemActions.open_url(url_to_open, browser_name)

    # # NEW: Safe application termination
    PROTECTED_PROCESSES = {"explorer.exe", "system", "winlogon.exe", "csrss.exe", "smss.exe", "wininit.exe", "lsass.exe", "services.exe"}

    @staticmethod
    def close_app(target: str = None) -> Tuple[bool, str]:
        """# NEW: Safely closes the focused window or a named application.
        
        Args:
            target: App name (e.g. 'chrome', 'spotify') or None/'this' for focused window.
        Returns:
            (success: bool, message: str)
        """
        def _safe_terminate(proc) -> Tuple[bool, str]:
            """Attempt graceful terminate, fallback to kill. Never touches protected processes."""
            try:
                name = proc.name().lower()
                if name in SystemActions.PROTECTED_PROCESSES:
                    return False, f"Refusing to close protected process: {name}"
                
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except psutil.TimeoutExpired:
                    logging.warning(f"Process {name} did not exit after terminate, escalating to kill.")
                    proc.kill()
                
                logging.info(f"Closed process: {name} (PID {proc.pid})")
                return True, name
            except psutil.AccessDenied:
                return False, f"Access denied when closing {proc.name()}"
            except psutil.NoSuchProcess:
                return True, "already_gone"  # Already closed — treat as success
            except Exception as e:
                logging.error(f"Unexpected error closing process: {e}")
                return False, str(e)

        # --- Branch A: Close currently focused window ---
        if not target or target.strip().lower() in ("this", "this app", "current", "current app"):
            try:
                hwnd = win32gui.GetForegroundWindow()
                if not hwnd:
                    return False, "No foreground window found."
                
                win_title = win32gui.GetWindowText(hwnd) or "Unknown"
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                proc = psutil.Process(pid)
                
                success, msg = _safe_terminate(proc)
                if success:
                    return True, win_title
                return False, msg
            except Exception as e:
                logging.error(f"close_app (focused) error: {e}")
                return False, str(e)

        # --- Branch B: Close by name ---
        aliases = {
            "vs code": "code.exe",
            "vscode": "code.exe",
            "chrome": "chrome.exe",
            "brave": "brave.exe",
            "edge": "msedge.exe",
            "spotify": "spotify.exe",
            "notepad": "notepad.exe",
            "vlc": "vlc.exe",
            "discord": "discord.exe",
        }
        target_clean = target.lower().strip()
        exec_name = aliases.get(target_clean, target_clean if target_clean.endswith(".exe") else f"{target_clean}.exe")

        if exec_name.lower() in SystemActions.PROTECTED_PROCESSES:
            return False, f"Refusing to close protected process: {exec_name}"

        matched = [p for p in psutil.process_iter(['name', 'pid']) if p.info['name'].lower() == exec_name.lower()]

        if not matched:
            return False, f"No running process found for '{exec_name}'"

        results = [_safe_terminate(p) for p in matched]
        all_ok = all(ok for ok, _ in results)
        return all_ok, exec_name

    @staticmethod
    def close_web_tab(target: str) -> bool:
        """# NEW: Close a browser tab by finding window with target in title.
        
        Args:
            target: Website name or URL fragment (e.g., 'chatgpt', 'youtube', 'github.com')
        Returns:
            True if tab was found and closed, False otherwise
        """
        # Clean target: remove common URL prefixes
        target_clean = target.lower().strip()
        for prefix in ["https://", "http://", "www."]:
            target_clean = target_clean.replace(prefix, "")
        
        # Remove trailing slashes
        target_clean = target_clean.rstrip("/")
        
        found = False
        
        def callback(hwnd, _):
            nonlocal found
            
            # Skip invisible windows
            if not win32gui.IsWindowVisible(hwnd):
                return
            
            # Get window title
            title = win32gui.GetWindowText(hwnd).lower()
            
            # Check if target is in title (fuzzy match)
            if target_clean in title:
                try:
                    # Check if it's a browser window
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    proc_name = psutil.Process(pid).name().lower()
                    
                    # Only close tabs in browser windows
                    if any(browser in proc_name for browser in ["chrome", "brave", "msedge", "firefox", "opera"]):
                        # Focus the window
                        win32gui.ShowWindow(hwnd, 9)  # SW_RESTORE
                        win32gui.SetForegroundWindow(hwnd)
                        
                        # Small delay for window to stabilize
                        time.sleep(0.3)
                        
                        # Close the tab
                        pyautogui.hotkey('ctrl', 'w')
                        
                        found = True
                        logging.info(f"Closed browser tab: {target_clean} (window: {title[:50]})")
                except Exception as e:
                    logging.debug(f"Error closing tab for {target_clean}: {e}")
        
        # Enumerate all windows
        win32gui.EnumWindows(callback, None)
        
        return found


class ActionExecutor:
    """# UPDATED: Maps structured AI data or raw commands to system actions."""
    
    COMMAND_MAP = {
        "YouTube": {"play": "space", "pause": "space", "next": "l", "previous": "j"},
        "Spotify": {"play": "playpause", "pause": "playpause", "next": "nexttrack"},
        "General": {"play": "playpause", "pause": "playpause", "next": "nexttrack"}
    }
    
    # Shared keywords for UI highlighting
    MANUAL_KEYWORDS = ("play", "open", "launch", "start", "pause", "skip", "resume", "previous", "next", "go to", "close", "set routine", "activate", "list routines", "delete routine", "remove routine", "remove", "update", "add", "schedule", "delete scheduled", "list scheduled", "voice", "hi", "hello", "hey", "greetings")

    # # NEW: Central Response Map
    COMMAND_FEEDBACK = {
        "play": "Playing {song}, Sir.",
        "pause": "Pausing playback, Sir.",
        "resume": "Resuming playback, Sir.",
        "next": "Skipping to next track, Sir.",
        "previous": "Going back to previous track, Sir.",
        "open": "Opening {app}, Sir.",
        "focus": "Switching to {app}, Sir.",
        "close": "Closing {app}, Sir.",           # # NEW
        "close_this": "Closing current application, Sir."  # # NEW
    }

    @staticmethod
    def execute_manual(context_name: str, command: str, memory: JarvisMemory = None):
        """# UPDATED: Instant manual execution bypassing AI with Memory integration."""
        cmd_lower = command.lower().strip()
        
        # Helper to find browser in text
        def find_browser(text):
            for b in SystemActions.BROWSERS:
                if b in text: return b
            return None

        # # NEW: Manual "Open it again"
        if "open it again" in cmd_lower:
            if memory and memory.last_app:
                logging.info(f"Re-opening previous app: {memory.last_app}")
                SystemActions.open_app(memory.last_app)
            else:
                jarvis_say("No previous app found in memory.", Colors.RED)
            return

        # # NEW: Manual "Close" — close focused or named app OR browser tab
        if cmd_lower.startswith("close"):
            raw_target = cmd_lower.replace("close", "", 1).strip()

            # Handle "close tab" / "close this tab" / "close current tab"
            if raw_target in ("tab", "this tab", "current tab"):
                jarvis_say("Closing current tab, Sir.", Colors.CYAN)
                pyautogui.hotkey('ctrl', 'w')
                JarvisLogger.log_action({
                    "command": command,
                    "intent": "close_tab",
                    "target": "current",
                    "success": True
                })
                return

            # Determine if user means the focused window or a specific target
            is_this = not raw_target or raw_target in ("this", "this app", "current", "current app", "it")
            
            if is_this:
                # Close focused window
                feedback = ActionExecutor.COMMAND_FEEDBACK["close_this"]
                jarvis_say(feedback, Colors.CYAN)
                
                success, result = SystemActions.close_app(None)
                
                if success:
                    app_label = result if result != "already_gone" else "application"
                    logging.info(f"Closed app: {app_label}")
                    if memory:
                        memory.last_app = ""
                        memory.save_memory()
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "close_app",
                        "app": app_label,
                        "success": True
                    })
                else:
                    jarvis_say(f"Could not close — {result}", Colors.RED)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "close_app",
                        "app": "focused",
                        "success": False,
                        "error": result
                    })
            else:
                # Try closing browser tab first (for websites)
                if SystemActions.close_web_tab(raw_target):
                    jarvis_say(f"Closing {raw_target.capitalize()}, Sir.", Colors.CYAN)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "close_tab",
                        "target": raw_target,
                        "success": True
                    })
                else:
                    # Fallback to closing app by name
                    feedback = ActionExecutor.COMMAND_FEEDBACK["close"].format(app=raw_target.capitalize())
                    jarvis_say(feedback, Colors.CYAN)
                    
                    success, result = SystemActions.close_app(raw_target)
                    
                    if success:
                        app_label = result if result != "already_gone" else raw_target
                        logging.info(f"Closed app: {app_label}")
                        if memory:
                            memory.last_app = ""
                            memory.save_memory()
                        JarvisLogger.log_action({
                            "command": command,
                            "intent": "close_app",
                            "app": app_label,
                            "success": True
                        })
                    else:
                        jarvis_say(f"Could not close — {result}", Colors.RED)
                        JarvisLogger.log_action({
                            "command": command,
                            "intent": "close_app",
                            "app": raw_target,
                            "success": False,
                            "error": result
                        })
            return

        # A. Manual "Open/Launch"
        if cmd_lower.startswith(("open", "launch", "start")):
            is_browser = any(kw in cmd_lower for kw in ["browser", "web", "online"])
            browser = find_browser(cmd_lower)

            # # UPDATED: Safe verb extraction — strip only the leading verb, never
            #            replace() the whole string (would corrupt URLs like
            #            "code-pal-launch.vercel.app" where "launch" is a substring).
            raw = command.strip()  # preserve original casing
            for verb in ("open", "launch", "start", "Open", "Launch", "Start"):
                if raw.lower().startswith(verb.lower()):
                    raw = raw[len(verb):].strip()
                    break

            # Strip trailing browser/platform modifiers ONLY when no URL is present.
            # For URLs we must not touch anything after the verb.
            target = raw.lower()

            if not SystemActions.is_url(target):
                # Safe to clean modifiers — these only appear in non-URL commands
                for kw in ("in browser", "on browser", "on web", "locally"):
                    target = target.replace(kw, "")
                    raw = raw.lower().replace(kw, "")
                # "on" alone — only strip as a trailing word, never mid-string
                if target.endswith(" on"):
                    target = target[:-3]
                    raw = raw[:-3]
                target = target.strip()
                raw = raw.strip()

            # # NEW: Debug log so URL corruption is immediately visible in logs
            logging.debug(f"open_app RAW TARGET: {raw!r}")

            # # UPDATED: URL-aware feedback
            if SystemActions.is_url(target):
                display = SystemActions.normalize_url(raw)
                feedback = f"Opening {display}, Sir."
            else:
                feedback = ActionExecutor.COMMAND_FEEDBACK["open"].format(
                    app=target.capitalize()) if target else "Opening your request, Sir."
            jarvis_say(feedback, Colors.CYAN)

            SystemActions.open_app(target, force_browser=is_browser, browser_name=browser)

            # # NEW: Track browser and app usage (behavior tracking)
            if memory:
                memory.last_app = target
                
                # Track browser usage if opening a browser
                if browser:
                    BehaviorTracker.track_browser(memory, browser)
                
                # Track app usage
                if not SystemActions.is_url(target):
                    BehaviorTracker.track_app(memory, target)
                
                memory.save_memory()

            # # NEW: Log the action
            JarvisLogger.log_action({
                "command": command,
                "intent": "open_app",
                "success": True,
                "app": target,
                "browser": browser
            })
            return

        # B. Manual "Go To" (Focus window)
        if cmd_lower.startswith("go to"):
            target = cmd_lower.replace("go to", "").strip()
            
            # # UPDATED: Feedback before execution
            feedback = ActionExecutor.COMMAND_FEEDBACK["focus"].format(app=target.capitalize()) if target else "Switching to your request, Sir."
            jarvis_say(feedback, Colors.CYAN)
            
            success = SystemActions.focus_app(target)
            if not success:
                # If app not running, fall back to opening it
                SystemActions.open_app(target)
                success = True
            
            if memory:
                memory.last_app = target
                memory.save_memory()

            # # NEW: Log the action
            JarvisLogger.log_action({
                "command": command,
                "intent": "focus_app",
                "success": success,
                "app": target
            })
            return

        # C. Manual "Play"
        if cmd_lower.startswith("play"):
            song_query = cmd_lower.replace("play ", "")
            
            # # UPDATED: Logic to use memory defaults
            platform = "spotify" if "on spotify" in cmd_lower else ("youtube" if "on youtube" in cmd_lower else (memory.last_platform if memory else "youtube"))
            browser = find_browser(cmd_lower)
            
            if not browser and memory:
                browser = memory.last_browser
                if browser: logging.info(f"Using previous browser: {browser}")

            # # NEW: Track song and generate contextual response (behavior tracking)
            song_name = song_query.strip()
            if memory:
                BehaviorTracker.track_song(memory, song_name)
                feedback = BehaviorTracker.music_response(memory, song_name)
            else:
                feedback = f"Playing '{song_name.capitalize()}', Sir."
            
            jarvis_say(feedback, Colors.CYAN)

            MediaSearcher.play_song(song_query.strip(), platform=platform, browser_exec=browser)
            
            if memory: 
                memory.last_song = song_query.strip()
                memory.last_platform = platform
                memory.last_browser = browser if browser else memory.last_browser
                memory.save_memory()

            # # NEW: Log the action
            JarvisLogger.log_action({
                "command": command,
                "intent": "play_song",
                "success": True,
                "song": song_query.strip(),
                "platform": platform,
                "browser": browser
            })
            return

        # # UPDATED: Manual Playback Controls — background-first with focused fallback
        playback_map = {
            "pause":    ("playpause", ActionExecutor.COMMAND_FEEDBACK["pause"]),
            "resume":   ("playpause", ActionExecutor.COMMAND_FEEDBACK["resume"]),
            "skip":     ("nexttrack", ActionExecutor.COMMAND_FEEDBACK["next"]),
            "next":     ("nexttrack", ActionExecutor.COMMAND_FEEDBACK["next"]),
            "previous": ("prevtrack", ActionExecutor.COMMAND_FEEDBACK["previous"]),
            "prev":     ("prevtrack", ActionExecutor.COMMAND_FEEDBACK["previous"]),
        }

        # # NEW: YouTube-specific keyboard shortcuts (used only in fallback, window must be focused)
        YOUTUBE_FALLBACK_KEYS = {
            "playpause": "k",       # k = play/pause on YouTube
            "nexttrack":  "l",      # l = skip forward / next on YouTube Music
            "prevtrack":  "j",      # j = skip back / previous on YouTube Music
        }

        # # NEW: Attempt OS-level media key, verify effect, fallback to focused window if needed
        def _send_media_key_with_fallback(media_key: str) -> bool:
            """
            1. Snapshot window titles before sending key (proxy for state change).
            2. Send OS-level media key (background, no focus change).
            3. Wait briefly and re-snapshot.
            4. If titles changed → success.
            5. If no change detected → fallback: focus existing media window and send
               the correct shortcut key directly. Never opens a new window.
            Returns True if either path likely succeeded.
            """
            def _snapshot_titles() -> set:
                """Collect visible window titles as a lightweight state proxy."""
                titles = set()
                def cb(hwnd, _):
                    if win32gui.IsWindowVisible(hwnd):
                        t = win32gui.GetWindowText(hwnd).strip()
                        if t:
                            titles.add(t)
                win32gui.EnumWindows(cb, None)
                return titles

            # --- Step 1: Baseline snapshot ---
            before = _snapshot_titles()

            # --- Step 2: PRIMARY — OS-level media key (invisible, background-safe) ---
            pyautogui.press(media_key)
            time.sleep(0.5)

            # --- Step 3: Verify via title change (e.g. Spotify/YT Music update title) ---
            after = _snapshot_titles()
            if before != after:
                logging.info(f"Media key '{media_key}' confirmed effective (title changed).")
                return True

            # --- Step 4: FALLBACK — focus existing media window, send direct shortcut ---
            # NEVER opens a new window; only acts on an already-open one
            logging.info(f"Media key '{media_key}' had no detected effect. Trying focused fallback.")

            found, hwnd, media_type = SystemActions.find_media_window()
            if not found or not hwnd:
                logging.info("No media window found for fallback.")
                return False  # Nothing to fall back to

            try:
                # Restore and focus the existing window (no new tab/browser opened)
                win32gui.ShowWindow(hwnd, 9)        # SW_RESTORE
                win32gui.SetForegroundWindow(hwnd)
                time.sleep(0.25)                    # Let focus settle

                if media_type == "youtube":
                    yt_key = YOUTUBE_FALLBACK_KEYS.get(media_key, media_key)
                    pyautogui.press(yt_key)
                    logging.info(f"YouTube fallback key sent: '{yt_key}'")
                else:
                    # Spotify / VLC / others respond to media keys once focused
                    pyautogui.press(media_key)
                    logging.info(f"Focused fallback media key sent: '{media_key}'")

                return True

            except Exception as e:
                logging.warning(f"Focused fallback failed: {e}")
                return False

        for key_word, (media_key, feedback) in playback_map.items():
            if cmd_lower.startswith(key_word):

                # 1. Guard: confirm a media app is actually running
                media_active = SystemActions.is_media_active()

                # 2. State-aware guards (prevent double-pause / double-resume)
                if memory:
                    if key_word == "pause":
                        if not memory.is_playing or not media_active:
                            jarvis_say("System is already quiet, Sir.", Colors.YELLOW)
                            return
                        memory.is_playing = False
                        memory.save_memory()

                    elif key_word == "resume":
                        if memory.is_playing and media_active:
                            jarvis_say("Music is already playing, Sir.", Colors.YELLOW)
                            return
                        if not memory.last_song and not media_active:
                            jarvis_say("No music going on, Sir. Want me to play something?", Colors.CYAN)
                            return
                        memory.is_playing = True
                        memory.save_memory()
                else:
                    if key_word in ("pause", "resume") and not media_active:
                        jarvis_say("No active media found, Sir.", Colors.YELLOW)
                        return

                # 3. Feedback
                jarvis_say(feedback, Colors.CYAN)

                # 4. # NEW: Send key with automatic fallback
                _send_media_key_with_fallback(media_key)

                # 5. Update playback state for skip/next/previous
                if key_word in ("skip", "next", "previous", "prev") and memory:
                    memory.is_playing = True
                    memory.save_memory()

                return


    @staticmethod
    def execute(context_name: str, command: str, ai_data: Dict = None, memory: JarvisMemory = None):
        """# UPDATED: Handles AI data with memory persistence."""
        
        # Scenario A: Use AI Structured Data
        if ai_data and ai_data.get("type") == "command":
            intent = ai_data.get("intent")
            entities = ai_data.get("entities", {})
            
            if intent == "open_app":
                app = entities.get("app")
                platform = entities.get("platform")
                
                if app:
                    # # UPDATED: Feedback before execution
                    feedback = ActionExecutor.COMMAND_FEEDBACK["open"].format(app=app.capitalize())
                    jarvis_say(feedback, Colors.CYAN)
                    
                    SystemActions.open_app(app, browser_name=platform)
                    if memory: 
                        memory.last_app = app
                        memory.save_memory()
                    return
            
            if intent == "play_song":
                song = entities.get("song")
                platform = str(entities.get("platform", "")).lower()
                browser = str(entities.get("browser", "")).lower()
                
                def detect_browser(text):
                    text = text.lower()
                    for b in SystemActions.BROWSERS:
                        if b in text: return b
                    return None

                detected_browser = detect_browser(platform) or detect_browser(browser) or detect_browser(command)

                if detected_browser:
                    browser = detected_browser
                    if detected_browser in platform: platform = "youtube"
                
                # Final defaults from memory
                if not platform or platform not in ["youtube", "spotify"]:
                    platform = memory.last_platform if memory else "youtube"
                
                if browser not in SystemActions.BROWSERS:
                    browser = memory.last_browser if memory else None

                if song:
                    # # UPDATED: Feedback before execution
                    song_name = song.capitalize()
                    feedback = ActionExecutor.COMMAND_FEEDBACK["play"].format(song=song_name)
                    jarvis_say(feedback, Colors.CYAN)

                    MediaSearcher.play_song(song, platform=platform, browser_exec=browser)
                    if memory: 
                        memory.last_song = song
                        memory.last_platform = platform
                        memory.last_browser = browser if browser else memory.last_browser
                        memory.save_memory()
                    
                    # # NEW: Log the AI action
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "play_song",
                        "success": True,
                        "song": song,
                        "platform": platform,
                        "browser": browser
                    })
                    return

            if intent == "get_system_info":
                info_type = entities.get("info_type", "all")
                response = SystemActions.get_time_info(info_type)
                jarvis_say(response)
                return

            if intent == "get_weather":
                location = entities.get("location") or "Ahmedabad"
                response = SystemActions.get_weather_info(location)
                jarvis_say(response)
                return

        # Scenario B: Rule-based Fallback (Legacy Logic)
        cmd_lower = command.lower().strip()
        
        # Rule-based "Open" (Handles 'open', 'opened', 'launch', etc)
        if any(kw in cmd_lower for kw in ["open", "opened", "launch", "start"]):
            # Detect modifiers
            is_browser = any(kw in cmd_lower for kw in ["browser", "web", "online"])
            
            # Extract target name (naive approach for fallback)
            words = cmd_lower.split()
            try:
                # Find index of the command verb
                verb_idx = next(i for i, w in enumerate(words) if w in ["open", "opened", "launch", "start"])
                target_words = words[verb_idx+1:]
                # Remove modifiers from target
                target = " ".join([w for w in target_words if w not in ["in", "on", "browser", "web", "online", "locally", "local"]]).strip()
                
                # # UPDATED: Feedback before execution
                feedback = ActionExecutor.COMMAND_FEEDBACK["open"].format(app=target.capitalize()) if target else "Opening your request, Sir."
                jarvis_say(feedback, Colors.CYAN)
                
                SystemActions.open_app(target, force_browser=is_browser)
                return
            except: pass
            
        # Rule-based "Play"
        if cmd_lower.startswith("play ") and len(cmd_lower.split()) > 1:
            song_query = cmd_lower.replace("play ", "")
            platform = "youtube"
            # Basic platform extraction for fallback
            if " on spotify" in song_query:
                platform = "spotify"
                song_query = song_query.replace(" on spotify", "")
            
            # # UPDATED: Feedback before execution
            song_name = song_query.strip().capitalize()
            feedback = ActionExecutor.COMMAND_FEEDBACK["play"].format(song=song_name) if song_name else "Playing your request, Sir."
            jarvis_say(feedback, Colors.CYAN)
            
            MediaSearcher.play_song(song_query.strip(), platform=platform)
            return

        # Keyboard shortcuts
        app_map = ActionExecutor.COMMAND_MAP.get(context_name, ActionExecutor.COMMAND_MAP["General"])
        keys = app_map.get(cmd_lower) or ActionExecutor.COMMAND_MAP["General"].get(cmd_lower)
        if keys:
            if isinstance(keys, list): pyautogui.hotkey(*keys)
            else: pyautogui.press(keys)
            return

        # Scenario C: No command found
        jarvis_say(ChatManager.get_response(command, context_name))





# # NEW: Routine Engine — define and execute multi-step command sequences
class RoutineEngine:
    """Manages named routines: create, persist, and execute multi-step command sequences."""

    ROUTINES_FILE = "routines.json"

    def __init__(self):
        self.routines: Dict[str, list] = {}
        self._load()

    # ------------------------------------------------------------------ persistence

    def _load(self):
        """Load routines from disk. Silently starts fresh if file is missing/corrupt."""
        if os.path.exists(self.ROUTINES_FILE):
            try:
                with open(self.ROUTINES_FILE, "r", encoding="utf-8") as f:
                    self.routines = json.load(f)
                logging.info(f"RoutineEngine: loaded {len(self.routines)} routine(s).")
            except Exception as e:
                logging.warning(f"RoutineEngine: could not load routines — {e}. Starting fresh.")
                self.routines = {}
        else:
            self.routines = {}

    def _save(self):
        """Persist routines to disk."""
        try:
            with open(self.ROUTINES_FILE, "w", encoding="utf-8") as f:
                json.dump(self.routines, f, indent=2)
        except Exception as e:
            logging.error(f"RoutineEngine: failed to save routines — {e}")

    # ------------------------------------------------------------------ create

    def create(self, name: str, steps: list):
        """
        Save a new (or overwrite existing) routine.
        steps: list of {"cmd": str, "delay": float}
        """
        self.routines[name.lower().strip()] = steps
        self._save()
        logging.info(f"RoutineEngine: saved routine '{name}' with {len(steps)} step(s).")

    # ------------------------------------------------------------------ execute

    def execute(self, name: str, engine=None, memory=None) -> bool:
        """# UPDATED: Runs every step through the full JarvisEngine pipeline.
        
        Uses engine.handle_command() so each step goes through the same
        manual-first → AI routing that a live user command would.
        Falls back to ActionExecutor.execute_manual() if no engine provided.
        Skips failed steps — never aborts the whole routine.
        Returns True if routine was found, False if unknown.
        """
        key = name.lower().strip()
        steps = self.routines.get(key)

        if not steps:
            return False

        print()  # blank line before routine banner
        jarvis_say(f"Starting routine: {name.title()}, Sir.", Colors.CYAN)

        for i, step in enumerate(steps, start=1):
            cmd   = step.get("cmd", "").strip()
            delay = float(step.get("delay", 1))

            if not cmd:
                continue

            # # NEW: Guard against recursive routine calls (activate inside a routine)
            if cmd.lower().startswith("activate"):
                print(f"  {Colors.YELLOW}Step {i}: Skipping nested routine call '{cmd}' to prevent recursion.{Colors.END}")
                logging.warning(f"RoutineEngine: skipped recursive 'activate' in step {i} of '{name}'.")
                continue

            print(f"  {Colors.YELLOW}Step {i}: {cmd.capitalize()}{Colors.END}")

            try:
                # # UPDATED: Full pipeline — AI queries, chat, and manual commands all work
                if engine is not None:
                    engine.handle_command(cmd)
                else:
                    # Fallback: engine not available (e.g. called from tests)
                    ActionExecutor.execute_manual("General", cmd, memory=memory)
            except Exception as e:
                logging.warning(f"RoutineEngine: step {i} ('{cmd}') failed — {e}. Skipping.")
                print(f"  {Colors.RED}Step {i} failed, skipping.{Colors.END}")

            if delay > 0:
                time.sleep(delay)

        jarvis_say("Routine completed, Sir.", Colors.GREEN)
        print()  # blank line for spacing
        return True

    # ------------------------------------------------------------------ helpers

    def list_routines(self) -> list:
        return list(self.routines.keys())

    def delete(self, name: str) -> bool:
        key = name.lower().strip()
        if key in self.routines:
            del self.routines[key]
            self._save()
            return True
        return False

    # ------------------------------------------------------------------ smart editing (fuzzy matching)

    def _find_best_match(self, steps: list, query: str) -> Optional[int]:
        """# NEW: Find best matching step using fuzzy matching.
        Returns the index of the best match, or None if no good match found.
        """
        if not steps:
            return None
        
        # Extract commands and normalize to lowercase for matching
        commands = [step["cmd"].lower() for step in steps]
        query_lower = query.lower()
        
        # Use difflib to find close matches (cutoff=0.4 means 40% similarity minimum)
        matches = difflib.get_close_matches(query_lower, commands, n=1, cutoff=0.4)
        
        if matches:
            # Return the index of the matched command
            return commands.index(matches[0])
        return None

    def remove_step_by_text(self, name: str, query: str) -> Tuple[bool, str]:
        """# NEW: Remove a step from a routine using fuzzy text matching.
        Returns (success, message) tuple.
        """
        key = name.lower().strip()
        if key not in self.routines:
            return False, "Routine not found"
        
        idx = self._find_best_match(self.routines[key], query)
        if idx is None:
            return False, "No matching step found"
        
        removed = self.routines[key].pop(idx)
        self._save()
        return True, removed["cmd"]

    def update_step_by_text(self, name: str, old_query: str, new_cmd: str) -> Tuple[bool, str]:
        """# NEW: Update a step in a routine using fuzzy text matching.
        Returns (success, message) tuple.
        """
        key = name.lower().strip()
        if key not in self.routines:
            return False, "Routine not found"
        
        idx = self._find_best_match(self.routines[key], old_query)
        if idx is None:
            return False, "No matching step found"
        
        self.routines[key][idx]["cmd"] = new_cmd
        self._save()
        return True, new_cmd

    def add_step_by_text(self, name: str, cmd: str) -> Tuple[bool, str]:
        """# NEW: Add a new step to an existing routine.
        Returns (success, message) tuple.
        """
        key = name.lower().strip()
        if key not in self.routines:
            return False, "Routine not found"
        
        self.routines[key].append({"cmd": cmd, "delay": 1})
        self._save()
        return True, cmd


# # NEW: Scheduler Engine — delegates to Windows Task Scheduler (schtasks)
#         JARVIS does NOT need to stay running for scheduled tasks to fire.
class SchedulerEngine:
    """Creates, deletes, and lists Windows scheduled tasks that invoke jarvis.py --run."""

    # Prefix all task names so they're easy to identify and bulk-manage
    TASK_PREFIX = "JARVIS_"

    # # NEW: Day keyword maps ─────────────────────────────────────────────────

    # Special multi-day aliases → resolved to schtasks /d values
    SPECIAL_DAYS: Dict[str, str] = {
        "everyday":   "MON,TUE,WED,THU,FRI,SAT,SUN",
        "every day":  "MON,TUE,WED,THU,FRI,SAT,SUN",
        "daily":      "MON,TUE,WED,THU,FRI,SAT,SUN",
        "weekdays":   "MON,TUE,WED,THU,FRI",
        "weekends":   "SAT,SUN",
    }

    # Individual day names → schtasks abbreviations
    DAYS_MAP: Dict[str, str] = {
        "monday":    "MON",
        "tuesday":   "TUE",
        "wednesday": "WED",
        "thursday":  "THU",
        "friday":    "FRI",
        "saturday":  "SAT",
        "sunday":    "SUN",
        "mon": "MON", "tue": "TUE", "wed": "WED",
        "thu": "THU", "fri": "FRI", "sat": "SAT", "sun": "SUN",
    }

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _python_path() -> str:
        """Return the absolute path of the current Python interpreter."""
        return sys.executable

    @staticmethod
    def _script_path() -> str:
        """Return the absolute path of this script."""
        return os.path.abspath(__file__)

    @staticmethod
    def _run_schtasks(args: list) -> Tuple[bool, str]:
        """Run a schtasks command and return (success, output/error)."""
        try:
            result = subprocess.run(
                ["schtasks"] + args,
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                return True, result.stdout.strip()
            return False, (result.stderr or result.stdout).strip()
        except FileNotFoundError:
            return False, "schtasks not found — this feature requires Windows."
        except subprocess.TimeoutExpired:
            return False, "schtasks timed out."
        except Exception as e:
            return False, str(e)

    # # NEW: Day parser ───────────────────────────────────────────────────────

    @staticmethod
    def _parse_days(text: str) -> Tuple[Optional[str], Optional[str], str]:
        """
        # NEW: Extract day specification from a command string.

        Checks special keywords first (longest match wins to avoid 'every day'
        matching 'day' inside 'everyday'), then individual day names.

        Returns:
            (days_csv, matched_keyword, cleaned_text)
            days_csv        — e.g. "MON,TUE,WED,THU,FRI,SAT,SUN" or None
            matched_keyword — the raw keyword found, e.g. "everyday" or None
            cleaned_text    — original text with the day keyword stripped out
        """
        lower = text.lower()

        # Check special keywords — longest key first to avoid partial matches
        for key in sorted(SchedulerEngine.SPECIAL_DAYS, key=len, reverse=True):
            if key in lower:
                days_csv = SchedulerEngine.SPECIAL_DAYS[key]
                cleaned  = text.replace(key, "").strip()
                # Collapse any double spaces left behind
                while "  " in cleaned:
                    cleaned = cleaned.replace("  ", " ")
                return days_csv, key, cleaned

        # Check individual day names
        days_found = []
        cleaned = text
        for day_name, code in SchedulerEngine.DAYS_MAP.items():
            if day_name in lower and code not in days_found:
                days_found.append(code)
                cleaned = cleaned.replace(day_name, "").strip()

        if days_found:
            return ",".join(days_found), None, cleaned

        return None, None, text  # no day found — caller decides (one-time)

    # ------------------------------------------------------------------ public API

    @staticmethod
    def schedule(task_name: str, time_str: str, command: str,
                 days: Optional[str] = None,
                 day_keyword: Optional[str] = None) -> Tuple[bool, str]:
        """
        # UPDATED: Create a Windows scheduled task — one-time, daily, or weekly.

        Args:
            task_name   : human label, e.g. "evening alarm"
            time_str    : 24-h or 12-h time, e.g. "21:00" or "9:00 PM"
            command     : any valid JARVIS command, e.g. "play lofi hip hop"
            days        : CSV of schtasks day codes, e.g. "MON,TUE,WED,THU,FRI"
                          None → one-time (/sc once)
            day_keyword : the matched keyword ("everyday"/"daily"/etc.) used to
                          choose /sc daily vs /sc weekly

        Returns:
            (success, task_name_used)
        """
        parsed_time = SchedulerEngine._parse_time(time_str)
        if not parsed_time:
            return False, f"Could not parse time '{time_str}'. Use formats like 21:00 or 9:00 PM."

        tn = SchedulerEngine.TASK_PREFIX + task_name.strip().replace(" ", "_")
        python = SchedulerEngine._python_path()
        script = SchedulerEngine._script_path()
        tr     = f'"{python}" "{script}" --run "{command}"'

        # # UPDATED: Choose correct schedule type
        if days is None:
            # One-time task
            sc_args = ["/sc", "once", "/st", parsed_time]

        elif day_keyword in ("everyday", "every day", "daily"):
            # /sc daily — simpler and more reliable than /sc weekly for all-7-days
            sc_args = ["/sc", "daily", "/st", parsed_time]

        else:
            # /sc weekly with specific days (weekdays / weekends / named days)
            sc_args = ["/sc", "weekly", "/d", days, "/st", parsed_time]

        ok, msg = SchedulerEngine._run_schtasks(
            ["/create", "/f", "/tn", tn, "/tr", tr] + sc_args
        )

        if ok:
            logging.info(f"SchedulerEngine: task '{tn}' created — {sc_args}.")
            return True, tn
        return False, msg

    @staticmethod
    def delete(task_name: str) -> Tuple[bool, str]:
        """# NEW: Delete a JARVIS scheduled task by its human label."""
        tn = SchedulerEngine.TASK_PREFIX + task_name.strip().replace(" ", "_")
        ok, msg = SchedulerEngine._run_schtasks(["/delete", "/tn", tn, "/f"])
        if ok:
            logging.info(f"SchedulerEngine: task '{tn}' deleted.")
            return True, tn
        return False, msg

    @staticmethod
    def list_tasks() -> list:
        """# NEW: Return all JARVIS-created scheduled tasks as a list of name strings."""
        ok, output = SchedulerEngine._run_schtasks([
            "/query", "/fo", "LIST", "/v"
        ])
        if not ok or not output:
            return []

        tasks = []
        for line in output.splitlines():
            if line.strip().startswith("TaskName:") and SchedulerEngine.TASK_PREFIX in line:
                raw = line.split("TaskName:")[-1].strip()
                # Strip leading backslash added by schtasks
                tasks.append(raw.lstrip("\\"))
        return tasks

    # ------------------------------------------------------------------ time parser

    @staticmethod
    def _parse_time(raw: str) -> Optional[str]:
        """
        # NEW: Normalise a user-supplied time string to HH:MM (24-h).
        Accepts: "21:00", "9:00 PM", "9 PM", "21.00", "9:30pm", "9:30PM"
        """
        # Normalise: uppercase, replace dots, insert space before AM/PM if missing
        raw = raw.strip().upper().replace(".", ":")
        import re as _re
        raw = _re.sub(r'(\d)(AM|PM)', r'\1 \2', raw)  # "9:30PM" → "9:30 PM"

        formats = [
            "%I:%M %p",   # 9:30 PM
            "%I %p",      # 9 PM
            "%H:%M",      # 21:00
            "%H",         # 21
        ]
        for fmt in formats:
            try:
                t = datetime.strptime(raw, fmt)
                return t.strftime("%H:%M")
            except ValueError:
                continue
        return None


class JarvisEngine:
    """# UPDATED: Coordinating engine with Hybrid AI Routing (Screen Tracking Disabled)."""

    def __init__(self):
        self.memory = JarvisMemory()
        # NEW: Set global rate limiter for static AI classes
        global rate_limiter
        rate_limiter = RateLimiter(self.memory)
        self.rate_limiter = rate_limiter
        self.current_context = "General"
        self.running = False
        self.routine_engine = RoutineEngine()  # # NEW
        
        # # NEW: Handle daily start (behavior tracking)
        BehaviorTracker.handle_daily_start(self.memory)

    def handle_command(self, command: str):
        """# UPDATED: Manual-First Routing with Memory & Learning."""
        cmd_lower = command.lower().strip()
        
        # # NEW: Check for logout command (behavior tracking)
        if BehaviorTracker.is_logout_command(cmd_lower):
            BehaviorTracker.handle_daily_end(self.memory)
            jarvis_say("Logging out. Rest well, Sir.", Colors.GREEN)
            self.running = False
            return
        
        # # NEW: Track command frequency (behavior tracking)
        BehaviorTracker.track_command(self.memory, command)
        
        # # NEW: Update last command in memory
        if self.memory:
            self.memory.last_command = command
            self.memory.save_memory()

        # # NEW: Routine Engine — intercept before fast-track so routine keywords
        #         never fall through to the AI brain
        # ── "set routine <name>" ──────────────────────────────────────────────
        if cmd_lower.startswith("set routine"):
            routine_name = cmd_lower.replace("set routine", "").strip()
            if not routine_name:
                jarvis_say("Please give the routine a name. Example: set routine work mode", Colors.YELLOW)
                return

            jarvis_say(f"Creating routine '{routine_name.title()}'. Enter commands one by one. Type done when finished.", Colors.CYAN)
            print(f"        Type {Colors.BOLD}'done'{Colors.END}{Colors.CYAN} when finished.{Colors.END}")

            steps = []
            step_num = 1
            while True:
                raw = live_input(f"  {Colors.YELLOW}Step {step_num} > {Colors.END}").strip()
                if not raw:
                    continue
                if raw.lower() == "done":
                    break
                steps.append({"cmd": raw, "delay": 1})
                print(f"  {Colors.GREEN}✓ Added: {raw}{Colors.END}")
                step_num += 1

            if steps:
                self.routine_engine.create(routine_name, steps)
                jarvis_say(f"Routine '{routine_name.title()}' saved with {len(steps)} step(s), Sir.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "set_routine", "name": routine_name, "steps": len(steps), "success": True})
            else:
                jarvis_say("No steps recorded. Routine not saved.", Colors.YELLOW)
            return

        # ── "activate <name>" ─────────────────────────────────────────────────
        if cmd_lower.startswith("activate"):
            routine_name = cmd_lower.replace("activate", "").strip()
            if not routine_name:
                names = self.routine_engine.list_routines()
                if names:
                    jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                else:
                    jarvis_say("No routines saved yet, Sir.", Colors.YELLOW)
                return

            found = self.routine_engine.execute(routine_name, engine=self, memory=self.memory)
            if not found:
                jarvis_say(f"No routine named '{routine_name.title()}' found, Sir.", Colors.RED)
                names = self.routine_engine.list_routines()
                if names:
                    jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
            JarvisLogger.log_action({"intent": "activate_routine", "name": routine_name, "success": found})
            return

        # ── "list routines" ───────────────────────────────────────────────────
        if cmd_lower.startswith("list routines"):
            names = self.routine_engine.list_routines()
            if names:
                jarvis_say("Saved routines:", Colors.CYAN)
                for n in names:
                    steps = self.routine_engine.routines[n]
                    print(f"  {Colors.YELLOW}• {n.title()}{Colors.END} — {len(steps)} step(s)")
            else:
                jarvis_say("No routines saved yet, Sir.", Colors.YELLOW)
            return

        # ── "delete routine <name>" / "remove routine <name>" ────────────────
        if cmd_lower.startswith("delete routine") or cmd_lower.startswith("remove routine"):
            routine_name = cmd_lower.replace("delete routine", "").replace("remove routine", "").strip()
            if not routine_name:
                jarvis_say("Please specify which routine to delete.", Colors.YELLOW)
                return
            deleted = self.routine_engine.delete(routine_name)
            if deleted:
                jarvis_say(f"Routine '{routine_name.title()}' deleted successfully, Sir.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "delete_routine", "name": routine_name, "success": True})
            else:
                jarvis_say(f"No routine named '{routine_name.title()}' found, Sir.", Colors.RED)
                names = self.routine_engine.list_routines()
                if names:
                    jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "delete_routine", "name": routine_name, "success": False})
            return

        # ── "remove <text> from routine <name>" ──────────────────────────────
        # NEW: Smart step removal using fuzzy matching
        # Examples: "remove play song from routine work"
        #           "remove open chrome from work"
        import re
        remove_pattern = r'remove\s+"([^"]+)"\s+from\s+(?:routine\s+)?(.+)'
        remove_match = re.search(remove_pattern, cmd_lower)
        if remove_match:
            query = remove_match.group(1).strip()
            routine_name = remove_match.group(2).strip()
            
            success, message = self.routine_engine.remove_step_by_text(routine_name, query)
            if success:
                jarvis_say(f"Removed step '{message}' from {routine_name.title()}, Sir.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "remove_step", "routine": routine_name, "step": message, "success": True})
            else:
                jarvis_say(f"Could not remove step: {message}", Colors.RED)
                if message == "Routine not found":
                    names = self.routine_engine.list_routines()
                    if names:
                        jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "remove_step", "routine": routine_name, "success": False})
            return

        # ── "update <old_text> to <new_text> in routine <name>" ──────────────
        # NEW: Smart step update using fuzzy matching
        # Examples: "update open chrome to open brave in routine work"
        #           "update play song to play lofi in work"
        update_pattern = r'update\s+"([^"]+)"\s+to\s+"([^"]+)"\s+in\s+(?:routine\s+)?(.+)'
        update_match = re.search(update_pattern, cmd_lower)
        if update_match:
            old_query = update_match.group(1).strip()
            new_cmd = update_match.group(2).strip()
            routine_name = update_match.group(3).strip()
            
            success, message = self.routine_engine.update_step_by_text(routine_name, old_query, new_cmd)
            if success:
                jarvis_say(f"Updated step to '{message}' in {routine_name.title()}, Sir.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "update_step", "routine": routine_name, "new_cmd": message, "success": True})
            else:
                jarvis_say(f"Could not update step: {message}", Colors.RED)
                if message == "Routine not found":
                    names = self.routine_engine.list_routines()
                    if names:
                        jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "update_step", "routine": routine_name, "success": False})
            return

        # ── "add <text> to routine <name>" ───────────────────────────────────
        # NEW: Add a new step to existing routine
        # Examples: "add open vscode to routine work"
        #           "add play music to work"
        add_pattern = r'add\s+"([^"]+)"\s+to\s+(?:routine\s+)?(.+)'
        add_match = re.search(add_pattern, cmd_lower)
        if add_match:
            new_cmd = add_match.group(1).strip()
            routine_name = add_match.group(2).strip()
            
            success, message = self.routine_engine.add_step_by_text(routine_name, new_cmd)
            if success:
                jarvis_say(f"Added new step '{message}' to {routine_name.title()}, Sir.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "add_step", "routine": routine_name, "step": message, "success": True})
            else:
                jarvis_say(f"Could not add step: {message}", Colors.RED)
                if message == "Routine not found":
                    names = self.routine_engine.list_routines()
                    if names:
                        jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "add_step", "routine": routine_name, "success": False})
            return

        # ── "schedule <command> at <time>" ───────────────────────────────────
        # Syntax examples:
        #   schedule open spotify at 21:00
        #   schedule play lofi everyday at 9:00 PM
        #   schedule open vscode on weekdays at 8:30
        #   schedule activate work mode on monday at 9:00
        if cmd_lower.startswith("schedule "):
            rest = command[len("schedule "):].strip()  # preserve original casing

            # Split on " at " (case-insensitive) — use last occurrence so
            # commands like "schedule open brave at home at 21:00" still work
            at_idx = rest.lower().rfind(" at ")
            if at_idx == -1:
                jarvis_say("Usage: schedule <command> [everyday|daily|weekdays|<day>] at <time>", Colors.YELLOW)
                jarvis_say("Example: schedule play lofi everyday at 21:00", Colors.YELLOW)
                return

            before_at = rest[:at_idx].strip()
            time_str  = rest[at_idx + 4:].strip()

            if not before_at:
                jarvis_say("Please specify a command to schedule.", Colors.YELLOW)
                return

            # # NEW: Extract day keyword from the command portion
            days_csv, day_keyword, sched_cmd = SchedulerEngine._parse_days(before_at)

            # Strip leading "on " / "for " connectors left after day extraction
            for prefix in ("on ", "for ", "every "):
                if sched_cmd.lower().startswith(prefix):
                    sched_cmd = sched_cmd[len(prefix):].strip()

            if not sched_cmd:
                jarvis_say("Please specify a command to schedule.", Colors.YELLOW)
                return

            task_label = sched_cmd[:40]

            # # UPDATED: Pass days and keyword so schedule() picks the right /sc type
            ok, result = SchedulerEngine.schedule(
                task_label, time_str, sched_cmd,
                days=days_csv, day_keyword=day_keyword
            )

            if ok:
                parsed = SchedulerEngine._parse_time(time_str)
                if day_keyword in ("everyday", "every day", "daily"):
                    feedback = f"Scheduled daily at {parsed}, Sir."
                elif days_csv and day_keyword:
                    feedback = f"Scheduled for {day_keyword} at {parsed}, Sir."
                elif days_csv:
                    feedback = f"Scheduled for {days_csv.replace(',', ', ')} at {parsed}, Sir."
                else:
                    feedback = f"Task scheduled — '{sched_cmd}' will run at {parsed}, Sir."
                jarvis_say(feedback, Colors.GREEN)
                JarvisLogger.log_action({
                    "intent": "schedule_task", "command": sched_cmd,
                    "time": parsed, "days": days_csv or "once",
                    "task": result, "success": True
                })
            else:
                jarvis_say(f"Could not schedule task — {result}", Colors.RED)
                JarvisLogger.log_action({
                    "intent": "schedule_task", "command": sched_cmd,
                    "time": time_str, "success": False, "error": result
                })
            return

        # ── "delete scheduled <name>" ─────────────────────────────────────────
        if cmd_lower.startswith("delete scheduled"):
            task_name = command[len("delete scheduled"):].strip()
            if not task_name:
                tasks = SchedulerEngine.list_tasks()
                if tasks:
                    jarvis_say("Scheduled tasks:", Colors.CYAN)
                    for t in tasks:
                        print(f"  {Colors.YELLOW}• {t}{Colors.END}")
                    jarvis_say("Usage: delete scheduled <name>", Colors.YELLOW)
                else:
                    jarvis_say("No scheduled tasks found, Sir.", Colors.YELLOW)
                return

            ok, result = SchedulerEngine.delete(task_name)
            if ok:
                jarvis_say(f"Scheduled task '{task_name}' deleted, Sir.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "delete_scheduled", "task": task_name, "success": True})
            else:
                jarvis_say(f"Could not delete task — {result}", Colors.RED)
                JarvisLogger.log_action({"intent": "delete_scheduled", "task": task_name,
                                         "success": False, "error": result})
            return

        # ── "list scheduled" ──────────────────────────────────────────────────
        if cmd_lower.startswith("list scheduled"):
            tasks = SchedulerEngine.list_tasks()
            if tasks:
                jarvis_say("Scheduled JARVIS tasks:", Colors.CYAN)
                for t in tasks:
                    print(f"  {Colors.YELLOW}• {t}{Colors.END}")
            else:
                jarvis_say("No scheduled tasks found, Sir.", Colors.YELLOW)
            return

        # 1. THE FAST TRACK: Manual Rules for Core Commands (Instant)
        manual_keywords = ActionExecutor.MANUAL_KEYWORDS
        
        # Check for fast chat response first
        fast_chat = ChatManager.get_fast_response(cmd_lower)
        if fast_chat:
            jarvis_say(fast_chat)
            return

        if cmd_lower.startswith(manual_keywords) or cmd_lower in manual_keywords or "open it again" in cmd_lower:
            # Bypasses AI for instant execution
            ActionExecutor.execute_manual(self.current_context, command, memory=self.memory)
            
            # # NEW: Run learning occasionally
            import random
            if random.randint(1, 3) == 1:
                JarvisLearner.update_preferences_from_logs(self.memory)
            return

        # 2. THE AI BRAIN: For everything else
        response = None
        action_to_take = None
        
        with LoadingAnimation():
            # Run AI processing inside the animation block
            ai_data = IntentRouter.route(command)
            
            if ai_data.get("type") == "command" and ai_data.get("confidence", 0) > 60:
                action_to_take = ai_data
            elif ai_data.get("type") == "chat":
                response = ChatManager.generate_ai_response(command)
            else:
                response = ChatManager.get_response(command, self.current_context)
        
        # UPDATED: Execute actions and prints ONLY after animation has completely finished clearing
        if action_to_take:
            ActionExecutor.execute(self.current_context, command, ai_data=action_to_take, memory=self.memory)
        elif response:
            jarvis_say(response)
            # Log chat success
            if ai_data.get("type") == "chat":
                JarvisLogger.log_action({"command": command, "intent": "chat", "success": True})
            
        # # NEW: Run learning after AI cycle
        JarvisLearner.update_preferences_from_logs(self.memory)

    def start(self):
        self.running = True
        logging.info("Hybrid Engine online (Privacy Mode).")

    def stop(self):
        self.running = False

def live_input(prompt):
    """# UPDATED: Custom Windows input with live syntax highlighting and Voice Support."""
    input_str = ""
    
    def redraw():
        color = Colors.MAGENTA
        # Highlight based on manual keywords
        if any(input_str.lower().startswith(kw) for kw in ActionExecutor.MANUAL_KEYWORDS):
            color = Colors.BLUE
        elif input_str.lower() in ['exit', 'quit']:
            color = Colors.ORANGE
        
        # Clear line and redraw with prompt and colored input
        sys.stdout.write('\r' + ' ' * (len(prompt) + len(input_str) + 30) + '\r')
        sys.stdout.write(prompt + color + input_str + Colors.END)
        sys.stdout.flush()

    redraw() # Show initial prompt
    
    while True:
        char = msvcrt.getch()
        
        if char == b'\r': # Enter
            if input_str.lower().strip() == "voice":
                voice_text = VoiceManager.capture_voice_input()
                sys.stdout.write('\r' + ' ' * 100 + '\r' + prompt)
                if voice_text:
                    input_str = voice_text
                    redraw()
                    continue
                else:
                    input_str = ""
                    redraw()
                    continue
            
            sys.stdout.write('\n')
            return input_str
            
        elif char == b'\x0c': # Ctrl+L for Voice
            voice_text = VoiceManager.capture_voice_input()
            sys.stdout.write('\r' + ' ' * 100 + '\r' + prompt)
            if voice_text: input_str = voice_text
            redraw()
            continue

        elif char == b'\x1b': # ESC to clear
            sys.stdout.write('\r' + ' ' * (len(prompt) + len(input_str) + 20) + '\r' + prompt)
            input_str = ""
            sys.stdout.flush()
            continue

        elif char == b'\x08': # Backspace
            if len(input_str) > 0:
                input_str = input_str[:-1]
                redraw()
        elif char == b'\x03': # Ctrl+C
            raise KeyboardInterrupt
        else:
            try:
                input_str += char.decode('utf-8')
                redraw()
            except: pass

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="J.A.R.V.I.S. Hybrid AI Engine")
    parser.add_argument(
        "--run",
        metavar="COMMAND",
        help="Execute a single JARVIS command and exit (used by scheduled tasks)."
    )
    parser.add_argument(
        "--no-voice",
        action="store_true",
        help="Disable voice output (silent / headless mode)."
    )
    args = parser.parse_args()

    # # NEW: Silence voice in headless/scheduled mode or when explicitly disabled
    if args.no_voice or args.run:
        _tts_state["enabled"] = False

    # # NEW: Headless / scheduled mode — execute one command and exit immediately.
    #         Windows Task Scheduler invokes this path; no terminal UI is needed.
    if args.run:
        logging.info(f"Scheduled execution: '{args.run}'")
        _jarvis = JarvisEngine()
        _jarvis.start()
        try:
            _jarvis.handle_command(args.run)
        except Exception as e:
            logging.error(f"Scheduled command failed: {e}")
        sys.exit(0)

    # ── Interactive mode (normal launch) ─────────────────────────────────────
    jarvis = JarvisEngine()
    jarvis.start()

    # NEW: Enhanced Startup Sequence
    greeting = SystemActions.get_startup_greeting()
    print("\n" + "="*50)
    print(f"  {Colors.CYAN}{Colors.BOLD}{greeting}{Colors.END}")
    print(f"  {Colors.YELLOW}{datetime.now().strftime('%A, %B %d | %I:%M %p')}{Colors.END}")
    print("="*50)
    print(f"  STATUS: {Colors.GREEN}{Colors.BOLD}SYSTEM ONLINE{Colors.END}")
    print("="*50 + "\n")
    # Speak greeting synchronously, pause 1 second, then say "System Online."
    def _startup_voice():
        safe_greeting = greeting.replace('"', "'")
        ps = (
            'Add-Type -AssemblyName System.Speech; '
            '$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
            '$s.Rate = 1; '
            f'$s.Speak("{safe_greeting}"); '
            'Start-Sleep -Milliseconds 900; '
            '$s.Speak("System Online.");'
        )
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        except Exception:
            pass
    threading.Thread(target=_startup_voice, daemon=True).start()
    
    try:
        while True:
            user_input = live_input(f"{Colors.BOLD}INPUT > {Colors.END}").strip()
            if user_input.lower() in ['exit', 'quit']:
                farewell = "System going offline, have a great day ahead Sir."
                print("\n" + "="*50)
                print(f"  {Colors.RED}{Colors.BOLD}{farewell}{Colors.END}")
                print("="*50 + "\n")
                speak(farewell)
                # Wait for farewell to finish speaking before exit
                time.sleep(4)
                break
            if user_input: jarvis.handle_command(user_input)
    except KeyboardInterrupt:
        jarvis.stop()