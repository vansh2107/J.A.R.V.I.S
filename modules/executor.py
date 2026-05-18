import logging
import time
import re
import random
import os
import pyautogui
import pyperclip
from typing import Dict, Any, Tuple, Optional, List
from modules.system import SystemActions
from modules.parser import CommandParser
from modules.whatsapp import WhatsAppMessenger
from modules.media import MediaController
from core.system_integration import system_integration

# Constants
SUPPORTED_BROWSERS  = ["chrome", "brave", "edge", "msedge", "firefox"]
SUPPORTED_PLATFORMS = ["youtube", "spotify"]
WEB_APPS = {
    "snapchat": "snapchat.com",
    "whatsapp": "web.whatsapp.com",
    "instagram": "instagram.com"
}

class ActionExecutor:
    """Maps structured AI data or raw commands to system actions."""
    
    COMMAND_MAP = {
        "YouTube": {"play": "space", "pause": "space", "next": "l", "previous": "j"},
        "Spotify": {"play": "playpause", "pause": "playpause", "next": "nexttrack"},
        "General": {"play": "playpause", "pause": "playpause", "next": "nexttrack"}
    }
    
    MANUAL_KEYWORDS = ("play", "open", "launch", "start", "pause", "skip", "resume", "previous", "next", "go to", "close", "mute", "unmute", "silence", "volume", "increase volume", "decrease volume", "set routine", "activate", "list routines", "delete routine", "remove routine", "remove", "update", "add", "schedule", "delete scheduled", "list scheduled", "voice", "hi", "hello", "hey", "greetings", "reply", "send message", "whatsapp", "screenshot", "take screenshot", "capture screen")

    COMMAND_FEEDBACK = {
        "play": "Playing {song}, Boss.",
        "pause": "Pausing playback, Boss.",
        "resume": "Resuming playback, Boss.",
        "next": "Skipping to next track, Boss.",
        "previous": "Going back to previous track, Boss.",
        "open": "Opening {app}, Boss.",
        "focus": "Switching to {app}, Boss.",
        "close": "Closing {app}, Boss.",
        "close_this": "Closing current application, Boss."
    }

    @staticmethod
    def execute_manual(command: str, memory=None, say_fn=None):
        cmd_lower = command.lower().strip()
        
        # Voice Control
        if cmd_lower in ("mute", "mute voice", "silence", "shut up", "be quiet", "mute jarvis", "mute yourself"):
            if say_fn: say_fn("Voice muted, Boss.", "YELLOW")
            return {"action": "mute"}
        
        if cmd_lower in ("unmute", "unmute voice", "speak", "talk", "voice on", "unmute jarvis", "unmute yourself"):
            if say_fn: say_fn("Voice restored, Boss.", "GREEN")
            return {"action": "unmute"}

        # WhatsApp
        if "whatsapp" in cmd_lower and "that" in cmd_lower:
            parsed = CommandParser.parse_whatsapp(command)
            if parsed["valid"]:
                success, feedback = WhatsAppMessenger.send(parsed["target"], parsed["message"], say_fn=say_fn)
                return {"action": "whatsapp", "success": success, "feedback": feedback}

        # Open App
        if cmd_lower.startswith(("open", "launch", "start")):
            parsed = CommandParser.parse_open(command)
            target = parsed["app"]
            
            # Check if app is already running
            running = system_integration.processes.get_running_apps()
            if target.lower() in [r.lower() for r in running]:
                if say_fn: say_fn(f"Switching to {target}, Boss.", "CYAN")
                system_integration.windows.focus_window(target)
                return {"action": "focus", "target": target}

            if say_fn: say_fn(f"Opening {target}, Boss.", "CYAN")
            SystemActions.open_url(target, browser_name=parsed["browser"])
            return {"action": "open", "target": target}

        # Focus / Switch App
        if cmd_lower.startswith(("focus", "switch to", "go to")):
            target = cmd_lower.replace("focus", "").replace("switch to", "").replace("go to", "").strip()
            if say_fn: say_fn(f"Switching to {target}, Boss.", "CYAN")
            system_integration.windows.focus_window(target)
            return {"action": "focus", "target": target}

        # Kill / Close App
        if cmd_lower.startswith(("kill", "force close", "terminate")):
            target = cmd_lower.replace("kill", "").replace("force close", "").replace("terminate", "").strip()
            if say_fn: say_fn(f"Terminating {target}, Boss.", "RED")
            system_integration.processes.kill_process(target)
            return {"action": "kill", "target": target}

        # Media Control
        if any(cmd_lower.startswith(kw) for kw in ["play", "pause", "resume", "skip", "next", "previous"]):
            action = cmd_lower.split()[0]
            success, message = MediaController.execute_control(action, memory=memory)
            if say_fn: say_fn(message, "GREEN" if success else "RED")
            return {"action": "media", "success": success, "message": message}

        return None
