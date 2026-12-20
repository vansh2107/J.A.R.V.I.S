from memory.persistent_memory import JarvisMemory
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

class ActionExecutor:
    """# UPDATED: Maps structured AI data or raw commands to system actions."""
    
    COMMAND_MAP = {
        "YouTube": {"play": "space", "pause": "space", "next": "l", "previous": "j"},
        "Spotify": {"play": "playpause", "pause": "playpause", "next": "nexttrack"},
        "General": {"play": "playpause", "pause": "playpause", "next": "nexttrack"}
    }
    
    # Shared keywords for UI highlighting
    MANUAL_KEYWORDS = ("play", "open", "launch", "start", "pause", "skip", "resume", "previous", "next", "go to", "close", "mute", "unmute", "silence", "volume", "increase volume", "decrease volume", "set routine", "activate", "list routines", "delete routine", "remove routine", "remove", "update", "add", "schedule", "delete scheduled", "list scheduled", "voice", "hi", "hello", "hey", "greetings", "reply", "send message", "whatsapp", "screenshot", "take screenshot", "capture screen")

    # # NEW: Central Response Map
    COMMAND_FEEDBACK = {
        "play": "Playing {song}, Boss.",
        "pause": "Pausing playback, Boss.",
        "resume": "Resuming playback, Boss.",
        "next": "Skipping to next track, Boss.",
        "previous": "Going back to previous track, Boss.",
        "open": "Opening {app}, Boss.",
        "focus": "Switching to {app}, Boss.",
        "close": "Closing {app}, Boss.",           # # NEW
        "close_this": "Closing current application, Boss."  # # NEW
    }

    @staticmethod
    def execute_manual(context_name: str, command: str, memory: JarvisMemory = None):
        """# UPDATED: Instant manual execution bypassing AI with Memory integration."""
        from jarvis import jarvis_say, mute_voice, unmute_voice, _extract_percent, close_web_app, shared_hud, persistent_memory, _take_screenshot, resolve_browser
        from execution.system_actions import SystemActions
        from awareness.behavior_tracker import BehaviorTracker
        from cognition.command_parser import CommandParser
        from execution.whatsapp_messenger import WhatsAppMessenger
        from utilities.logger import JarvisLogger
        from execution.media_search import MediaSearcher
        from execution.media_controller import MediaController
        
        WEB_APPS = SystemActions.WEB_APPS

        cmd_lower = command.lower().strip()
        
        # Helper to find browser in text
        def find_browser(text):
            for b in SystemActions.BROWSERS:
                if b in text: return b
            return None

        # # NEW: Manual "Open it again"
        if "open it again" in cmd_lower:
            if memory and memory.last_app:
                logging.debug(f"Re-opening previous app: {memory.last_app}")
                SystemActions.open_app(memory.last_app)
            else:
                jarvis_say("No previous app found in memory.", Colors.RED)
            return

        # # NEW: WhatsApp Messaging
        # Triggers on: "reply to X on whatsapp that ...", "send message to X on whatsapp that ...",
        #              "whatsapp X that ...", "reply to X that ..."
        # IMPORTANT: "open whatsapp" / "open whatsapp app" must NOT match here —
        # those are open commands and must fall through to the open handler below.
        is_whatsapp_cmd = (
            (cmd_lower.startswith("reply to") and "that" in cmd_lower) or
            (cmd_lower.startswith("send") and "whatsapp" in cmd_lower and "that" in cmd_lower) or
            (cmd_lower.startswith("whatsapp") and "that" in cmd_lower)
        )
        if is_whatsapp_cmd:
            parsed = CommandParser.parse_whatsapp(command)
            if not parsed["valid"]:
                jarvis_say(
                    "Couldn't parse that. Try: 'reply to [name] on whatsapp that [message]', Boss.",
                    Colors.YELLOW
                )
                return
            target  = parsed["target"]
            message = parsed["message"]
            success, feedback = WhatsAppMessenger.send(target, message)
            if not success:
                jarvis_say(f"I couldn't confirm the contact — {feedback}", Colors.RED)
            return

        # # NEW: Voice Control — Mute/Unmute JARVIS voice
        if cmd_lower in ("mute", "mute voice", "silence", "shut up", "be quiet", "mute jarvis", "mute yourself"):
            mute_voice()
            print(f"JARVIS: {Colors.YELLOW}Voice muted, Boss.{Colors.END}")
            logging.debug("Voice output muted")
            return
        
        if cmd_lower in ("unmute", "unmute voice", "speak", "talk", "voice on", "unmute jarvis", "unmute yourself"):
            unmute_voice()
            jarvis_say("Voice restored, Boss.", Colors.GREEN)
            logging.debug("Voice output unmuted")
            return

        # # NEW: System Audio Mute/Unmute
        if cmd_lower in ("mute audio", "mute system", "mute sound", "mute volume"):
            success = SystemActions.mute_volume()
            if success:
                jarvis_say("System audio muted, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"command": command, "intent": "mute_audio", "success": True})
            else:
                jarvis_say("Could not mute audio, Boss.", Colors.RED)
                JarvisLogger.log_action({"command": command, "intent": "mute_audio", "success": False})
            return

        if cmd_lower in ("unmute audio", "unmute system", "unmute sound", "unmute volume"):
            success = SystemActions.unmute_volume()
            if success:
                jarvis_say("System audio unmuted, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"command": command, "intent": "unmute_audio", "success": True})
            else:
                jarvis_say("Could not unmute audio, Boss.", Colors.RED)
                JarvisLogger.log_action({"command": command, "intent": "unmute_audio", "success": False})
            return

        # # NEW: Volume Control — Increase/Decrease
        if cmd_lower.startswith(("increase volume", "volume up", "raise volume")):
            percent = _extract_percent(cmd_lower)
            success, new_level, message = SystemActions.increase_volume(percent)
            if success:
                level_str = f" — now at {new_level}%" if new_level >= 0 else ""
                jarvis_say(f"Volume increased{level_str}, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"command": command, "intent": "increase_volume", "percent": percent, "new_level": new_level, "success": True})
            else:
                jarvis_say(f"Could not increase volume, Boss. {message}", Colors.RED)
                JarvisLogger.log_action({"command": command, "intent": "increase_volume", "success": False, "error": message})
            return

        if cmd_lower.startswith(("decrease volume", "volume down", "lower volume", "reduce volume")):
            percent = _extract_percent(cmd_lower)
            success, new_level, message = SystemActions.decrease_volume(percent)
            if success:
                level_str = f" — now at {new_level}%" if new_level >= 0 else ""
                jarvis_say(f"Volume decreased{level_str}, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"command": command, "intent": "decrease_volume", "percent": percent, "new_level": new_level, "success": True})
            else:
                jarvis_say(f"Could not decrease volume, Boss. {message}", Colors.RED)
                JarvisLogger.log_action({"command": command, "intent": "decrease_volume", "success": False, "error": message})
            return

        if cmd_lower.startswith(("set volume", "volume")):
            level = _extract_percent(cmd_lower, default=0)
            if level:
                success = SystemActions.set_volume(level)
                if success:
                    jarvis_say(f"Volume set to {level}%, Boss.", Colors.GREEN)
                    JarvisLogger.log_action({"command": command, "intent": "set_volume", "level": level, "success": True})
                else:
                    jarvis_say("Could not set volume, Boss.", Colors.RED)
                    JarvisLogger.log_action({"command": command, "intent": "set_volume", "success": False})
            else:
                # "volume" alone — report current level
                current = SystemActions.get_current_volume()
                if current >= 0:
                    jarvis_say(f"Current volume is {current}%, Boss.", Colors.CYAN)
                else:
                    jarvis_say("Please specify a volume level, Boss. Example: set volume 50", Colors.YELLOW)
            return

        # # UPDATED: Manual "Close" — intent-aware close system
        if cmd_lower.startswith("close"):
            raw_target = cmd_lower.replace("close", "", 1).strip()
            app_name = raw_target

            # Handle "close tab" / "close this tab" / "close current tab"
            if raw_target in ("tab", "this tab", "current tab"):
                jarvis_say("Closing current tab, Boss.", Colors.CYAN)
                pyautogui.hotkey('ctrl', 'w')
                JarvisLogger.log_action({
                    "command": command,
                    "intent": "close_tab",
                    "target": "current",
                    "success": True
                })
                return

            if app_name:
                # Check if it's a known web app (Instagram, Snapchat, WhatsApp, etc.)
                web_app_names = list(WEB_APPS.keys())
                is_web_app = any(w in app_name for w in web_app_names)

                if is_web_app:
                    # Use tab-cycling close for browser-based apps
                    if close_web_app(app_name):
                        jarvis_say(f"Closed {app_name} tab, Boss.", Colors.GREEN)
                        JarvisLogger.log_action({
                            "command": command,
                            "intent": "close_tab",
                            "target": app_name,
                            "success": True
                        })
                    else:
                        jarvis_say(f"{app_name.capitalize()} tab not found, Boss.", Colors.YELLOW)
                        JarvisLogger.log_action({
                            "command": command,
                            "intent": "close_tab",
                            "target": app_name,
                            "success": False
                        })
                    return

                # For native apps / other targets — use intent-aware close
                success, result = SystemActions.close_app(app_name)
                if success:
                    jarvis_say(f"Closed {app_name}, Boss.", Colors.GREEN)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "close_app",
                        "target": app_name,
                        "result": result,
                        "success": True
                    })
                else:
                    jarvis_say(f"Could not close {app_name}, Boss.", Colors.RED)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "close_app",
                        "target": app_name,
                        "success": False,
                        "error": result
                    })
                return

            # If no target specified, close current window
            feedback = "Closing current window, Boss."
            jarvis_say(feedback, Colors.CYAN)
            
            success, result = SystemActions.close_app(None)
            
            if success:
                logging.debug(f"Closed: {result}")
                if memory:
                    memory.last_app = ""
                    memory.save_memory()
                JarvisLogger.log_action({
                    "command": command,
                    "intent": "close_app",
                    "target": raw_target,
                    "result": result,
                    "success": True
                })
            else:
                jarvis_say(f"Could not close — {result}", Colors.RED)
                JarvisLogger.log_action({
                    "command": command,
                    "intent": "close_app",
                    "target": raw_target,
                    "success": False,
                    "error": result
                })
            return

        # A. Manual "Open/Launch"
        if cmd_lower.startswith(("open", "launch", "start")):
            parsed      = CommandParser.parse_open(command)
            target      = parsed["app"]
            browser     = parsed["browser"]
            is_browser  = parsed["force_browser"]
            skip_files  = parsed["skip_files"]
            want_app    = parsed["want_app"]

            logging.debug(f"CommandParser: {parsed}")

            # ── Route through LauncherOrchestrator ────────────────────────────
            try:
                from modules.launcher import LauncherOrchestrator
                result = LauncherOrchestrator.launch(
                    raw_command  = command,
                    target       = target,
                    force_browser= is_browser,
                    browser_name = browser,
                    skip_files   = skip_files,
                    want_app     = want_app,
                    memory       = memory,
                )
                # open_app already called jarvis_say; only speak if there's extra feedback
                if result.get("feedback"):
                    jarvis_say(result["feedback"], Colors.CYAN)

                # HUD state
                try:
                    if result["success"]:
                        shared_hud.mark_success()
                    else:
                        shared_hud.mark_error()
                except Exception:
                    pass

            except Exception as e:
                logging.warning(f"LauncherOrchestrator failed, falling back: {e}")
                SystemActions.open_app(target, force_browser=is_browser,
                                       browser_name=browser, skip_files=skip_files,
                                       want_app=want_app)
                if memory:
                    memory.last_app = target
                    memory.save_memory()

            # Track usage
            if memory:
                if browser:
                    BehaviorTracker.track_browser(memory, browser)
                if not SystemActions.is_url(target):
                    BehaviorTracker.track_app(memory, target)
                memory.save_memory()

            JarvisLogger.log_action({
                "command": command, "intent": "open_app",
                "success": True, "app": target, "browser": browser,
            })

            # Update action context session state
            if SystemActions.is_url(target.lower()):
                action_ctx.update_ctx(last_opened_url=target, active_app=target)
            else:
                action_ctx.update_ctx(active_app=target)

            # Companion app suggestion
            try:
                companions = persistent_memory.suggest_companion_apps(target)
                if companions:
                    jarvis_say(f"You usually open {companions[0]} alongside {target}, Boss.", Colors.MAGENTA)
            except Exception:
                pass

            return

        # B. Manual "Go To" (Focus window)
        if cmd_lower.startswith("go to"):
            target = cmd_lower.replace("go to", "").strip()
            
            # # UPDATED: Feedback before execution
            feedback = ActionExecutor.COMMAND_FEEDBACK["focus"].format(app=target.capitalize()) if target else "Switching to your request, Boss."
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
            # # NEW: Use CommandParser for clean extraction
            parsed = CommandParser.parse_play(command)
            song_query = parsed["query"]
            platform = parsed["platform"] or (memory.last_platform if memory else "youtube")
            browser = parsed["browser"]
            
            if not browser:
                # Use resolve_browser: play_song → brave, else → chrome
                browser = resolve_browser("play_song", {"browser": parsed["browser"] or ""})
                if browser not in SystemActions.BROWSERS:
                    browser = memory.last_browser if memory else "brave"

            # # NEW: Track song and generate contextual response (behavior tracking)
            song_name = song_query.strip()
            if memory:
                BehaviorTracker.track_song(memory, song_name)
                feedback = BehaviorTracker.music_response(memory, song_name)
            else:
                feedback = f"Playing '{song_name.capitalize()}', Boss."
            
            jarvis_say(feedback, Colors.CYAN)

            MediaSearcher.play_song(song_query.strip(), platform=platform, browser_exec=browser)
            
            if memory: 
                memory.last_song = song_query.strip()
                memory.last_platform = platform
                memory.last_browser = browser if browser else memory.last_browser
                memory.save_memory()

            # Update action context so "play it" / "play that" works
            action_ctx.update_ctx(active_media=song_query.strip())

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

        # # NEW: Media Playback Controls — State-Aware Context-Intelligent System
        playback_actions = ["pause", "resume", "play", "skip", "next", "previous", "prev"]
        
        for action in playback_actions:
            if cmd_lower.startswith(action):
                # Execute control using MediaController
                success, message = MediaController.execute_control(action, memory=memory)
                
                if success:
                    feedback_map = {
                        "pause": "Pausing playback, Boss.",
                        "resume": "Resuming playback, Boss.",
                        "play": "Resuming playback, Boss.",
                        "skip": "Skipping to next track, Boss.",
                        "next": "Skipping to next track, Boss.",
                        "previous": "Going back to previous track, Boss.",
                        "prev": "Going back to previous track, Boss."
                    }
                    jarvis_say(feedback_map.get(action, f"{action.capitalize()} executed, Boss."), Colors.GREEN)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "media_control",
                        "action": action,
                        "success": True
                    })
                    # Wait for the skip/action to fully process before minimizing
                    time.sleep(0.8)
                    # Minimize the media window so it plays in the background
                    MediaSearcher._minimize_media_window()
                else:
                    if "already" in message.lower():
                        jarvis_say(message, Colors.YELLOW)
                    elif "no active media" in message.lower():
                        jarvis_say("No active media detected, Boss.", Colors.YELLOW)
                    else:
                        jarvis_say(f"Could not {action}: {message}", Colors.RED)
                    JarvisLogger.log_action({
                        "command": command,
                        "intent": "media_control",
                        "action": action,
                        "success": False,
                        "error": message
                    })
                
                return

        # Screenshot — manual keyword detection
        _SCREENSHOT_TRIGGERS = (
            "take screenshot", "take a screenshot", "capture screen",
            "screenshot this", "screenshot", "capture screenshot",
        )
        if any(cmd_lower == t or cmd_lower.startswith(t) for t in _SCREENSHOT_TRIGGERS):
            _take_screenshot(command)
            return


    @staticmethod
    def execute(context_name: str, command: str, ai_data: Dict = None, memory: JarvisMemory = None):
        from jarvis import jarvis_say, _take_screenshot, resolve_browser
        from execution.system_actions import SystemActions
        from cognition.command_parser import CommandParser
        from utilities.logger import JarvisLogger
        from execution.media_search import MediaSearcher
        from integrations.translator import TranslationEngine
        from cognition.data_analyzer import DataAnalyzer
        from execution.file_opener import FileOpener
        from interfaces.chat_manager import ChatManager

        # Scenario A: Use AI Structured Data
        if ai_data and ai_data.get("type") == "command":
            intent = ai_data.get("intent")
            entities = ai_data.get("entities", {})
            
            if intent == "open_app":
                app      = entities.get("app")
                platform = entities.get("platform", "")
                browser  = entities.get("browser", "")

                # Resolve browser: entity may come as "browser" or "platform"
                # e.g. "open youtube in brave" → browser="brave" or platform="brave"
                resolved_browser = None
                for candidate in (browser, platform):
                    c = str(candidate).lower().strip()
                    if c in SystemActions.BROWSERS:
                        resolved_browser = c
                        break

                if app:
                    try:
                        from modules.launcher import LauncherOrchestrator
                        # force_browser=True when a browser was explicitly named
                        result = LauncherOrchestrator.launch(
                            raw_command  = command,
                            target       = app,
                            force_browser= bool(resolved_browser),
                            browser_name = resolved_browser,
                            skip_files   = True,
                            want_app     = True,
                            memory       = memory,
                        )
                        if result.get("feedback"):
                            jarvis_say(result["feedback"], Colors.CYAN)
                    except Exception as e:
                        logging.warning(f"LauncherOrchestrator in execute() failed: {e}")
                        SystemActions.open_app(app, browser_name=resolved_browser or platform or None,
                                               want_app=True)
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
                
                # Use resolve_browser: play_song always uses brave unless explicitly overridden
                browser = resolve_browser("play_song", {"browser": browser if browser in SystemActions.BROWSERS else ""})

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

            if intent == "send_message":
                # AI-routed WhatsApp/messaging intent (fallback when the command
                # didn't match the deterministic intercept in jarvis.py). The
                # contact may be empty — resolve to the last sender/chat.
                from execution.whatsapp_messenger import WhatsAppMessenger
                from modules.action_context import action_ctx as _actx
                _contact = str(entities.get("contact", "") or "").strip()
                _msg     = str(entities.get("message", "") or "").strip()
                if not _contact:
                    _c = _actx.get_ctx()
                    _contact = _c.last_sender or _c.active_chat
                if not _contact or not _msg:
                    jarvis_say(
                        "Who should I send it to, Boss? Name the contact and the message.",
                        Colors.YELLOW
                    )
                    return
                jarvis_say(f"Sending to {_contact}, Boss...", Colors.CYAN)
                _ok, _fb = WhatsAppMessenger.send(_contact, _msg)
                if _ok:
                    jarvis_say("Message sent, Boss.", Colors.GREEN)
                else:
                    jarvis_say(f"I couldn't send that — {_fb}", Colors.RED)
                JarvisLogger.log_action({
                    "command": command, "intent": "whatsapp_send",
                    "success": _ok, "target": _contact, "source": "ai_router",
                })
                return

            if intent == "translate":
                text   = entities.get("text", "").strip()
                target = (entities.get("target_language", "") or "").strip()

                # ── Sanitization layer ────────────────────────────────────────
                # Always run the deterministic sanitizer on the original command.
                # It is more reliable than AI entity extraction for:
                #   - Romanized / multilingual text (Punjabi, Hindi, etc.)
                #   - Long phrases where AI includes "to <lang>" inside text
                #   - Missing target_language entity
                san_text, san_target = TranslationEngine.sanitize_translation_input(command)

                # Prefer sanitized values when:
                #   a) AI gave no text at all, OR
                #   b) AI text still contains a language separator ("to hindi", "into english")
                #   c) AI gave no target language
                _sep_pattern = re.compile(
                    r'\s+(to|into|in)\s+[a-zA-Z\-]+\s*$', re.IGNORECASE
                )
                if not text or _sep_pattern.search(text) or not target:
                    text   = san_text
                    target = san_target or "english"

                # Final guard
                target = target or "english"

                if not text:
                    jarvis_say("What exactly do you want me to translate, Boss?", Colors.RED)
                    return

                translated, detected = TranslationEngine.translate(text, target)

                # ── Unchanged-result retry ────────────────────────────────────
                # Google Translate sometimes returns the input unchanged when
                # it cannot detect the source language on the first attempt.
                # Retry once with explicit source-language hint (auto stays auto,
                # but a second call often succeeds after the first warms the cache).
                if translated.strip().lower() == text.strip().lower():
                    translated2, detected2 = TranslationEngine.translate(text, target)
                    if translated2.strip().lower() != text.strip().lower():
                        translated, detected = translated2, detected2

                # Check if translation itself is an error message
                if translated in ("Translation failed, Boss.", "Translation system is currently unavailable, Boss."):
                    jarvis_say(translated, Colors.RED)
                    return

                target_display = target.capitalize()
                jarvis_say(f'"{text}" in {target_display} is "{translated}"', Colors.GREEN)

                JarvisLogger.log_action({
                    "command": command,
                    "intent": "translate",
                    "text": text,
                    "target": target,
                    "detected_lang": detected,
                    "success": True,
                })
                return

            if intent == "analyze_data":
                file = entities.get("file", "").strip()

                if not file:
                    jarvis_say("Please specify a file to analyze, Boss. Example: analyze sales.csv", Colors.RED)
                    return

                # ── Path resolution (widest-first search) ─────────────────
                resolved = None

                # 1. Absolute path or already exists as-is
                if os.path.isabs(file) and os.path.exists(file):
                    resolved = file

                # 2. Exists relative to current working directory
                if not resolved:
                    cwd_path = os.path.join(os.getcwd(), file)
                    if os.path.exists(cwd_path):
                        resolved = cwd_path

                # 3. Exists in the JARVIS script directory
                if not resolved:
                    script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), file)
                    if os.path.exists(script_path):
                        resolved = script_path

                # 4. Use FileOpener to search the whole system (Desktop,
                #    Documents, Downloads, drives, etc.)
                if not resolved:
                    result = FileOpener.find(file)
                    if result:
                        candidate, _ = result
                        # Only accept data files, not folders
                        if os.path.isfile(candidate):
                            resolved = candidate

                # 5. Manual scan of common user directories as last resort
                if not resolved:
                    search_dirs = [
                        os.path.expandvars(r"%USERPROFILE%\Desktop"),
                        os.path.expandvars(r"%USERPROFILE%\Documents"),
                        os.path.expandvars(r"%USERPROFILE%\Downloads"),
                        os.path.expandvars(r"%USERPROFILE%"),
                    ]
                    for base in search_dirs:
                        candidate = os.path.join(base, file)
                        if os.path.exists(candidate):
                            resolved = candidate
                            break

                if not resolved:
                    jarvis_say(
                        f"Could not find '{file}' anywhere on your system, Boss. "
                        f"Try providing the full path.",
                        Colors.RED
                    )
                    JarvisLogger.log_action({"command": command, "intent": "analyze_data",
                                             "file": file, "success": False,
                                             "error": "file not found"})
                    return

                # Security check: Path Traversal Whitelisting
                from core.sandbox import SecureExecutionSandbox
                if not SecureExecutionSandbox.is_safe_path(resolved, policy=SecureExecutionSandbox.FILE_READ_POLICY):
                    jarvis_say("Access denied, Boss. The target file is outside whitelisted workspace/user boundaries.", Colors.RED)
                    JarvisLogger.log_action({"command": command, "intent": "analyze_data",
                                             "file": file, "success": False,
                                             "error": "path traversal violation"})
                    return

                file = resolved
                df, error = DataAnalyzer.load_file(file)

                if error:
                    jarvis_say(error, Colors.RED)
                    JarvisLogger.log_action({"command": command, "intent": "analyze_data",
                                             "file": file, "success": False, "error": error})
                    return

                # ── Insights ──────────────────────────────────────────────
                insights, numeric_cols = DataAnalyzer.analyze(df)
                for line in insights:
                    jarvis_say(line, Colors.GREEN)

                # ── Chart ─────────────────────────────────────────────────
                chart_path = os.path.join(os.path.dirname(file), "chart.png")
                chart = DataAnalyzer.generate_chart(df, numeric_cols, filename=chart_path)
                if chart:
                    jarvis_say(f"Chart saved: {chart}", Colors.CYAN)
                    try:
                        os.startfile(chart)   # auto-open on Windows
                    except Exception:
                        pass
                else:
                    jarvis_say("No numeric data available for chart generation.", Colors.YELLOW)

                # ── Prediction ────────────────────────────────────────────
                prediction = DataAnalyzer.predict(df, numeric_cols)
                if prediction is not None:
                    col_name = numeric_cols[0] if numeric_cols else "value"
                    jarvis_say(f"Predicted next {col_name}: {prediction}", Colors.YELLOW)

                JarvisLogger.log_action({
                    "command": command,
                    "intent": "analyze_data",
                    "file": file,
                    "rows": df.shape[0],
                    "cols": df.shape[1],
                    "success": True,
                })
                return

            if intent == "screenshot":
                _take_screenshot(command)
                return

            # ── Google actions the AI may route here ──────────────────────
            # The deterministic layer in integrations/google/commands.py runs
            # before the AI, but when a request reaches here (AI classified it,
            # or the phrase slipped past the prefixes) it must still execute.
            if intent in ("read_email", "draft_email", "schedule_event", "add_task"):
                from integrations.google.commands import google_command_layer
                _g_handled, _g_msg = google_command_layer.handle(command)
                if _g_handled:
                    jarvis_say(_g_msg, Colors.CYAN)
                    return

            # ── Media control ─────────────────────────────────────────────
            if intent == "media_control":
                from execution.media_controller import MediaController
                _act = str(entities.get("action", "") or "").strip().lower()
                if not _act:
                    m = re.search(r"\b(pause|resume|stop|skip|next|previous|prev|play)\b", command.lower())
                    _act = m.group(1) if m else "pause"
                _ok, _msg = MediaController.execute_control(_act, memory=memory)
                if _ok:
                    jarvis_say(f"{_act.capitalize()} executed, Boss.", Colors.GREEN)
                else:
                    jarvis_say(f"Could not {_act}: {_msg}", Colors.YELLOW)
                return

            # ── Close / focus a window ────────────────────────────────────
            if intent in ("close_app", "focus_app"):
                _target = str(entities.get("app", "") or "").strip()
                if _target:
                    if intent == "close_app":
                        _ok, _res = SystemActions.close_app(_target)
                        jarvis_say(f"Closed {_target}, Boss." if _ok
                                   else f"Could not close {_target}: {_res}", Colors.GREEN if _ok else Colors.RED)
                    else:
                        _ok = SystemActions.focus_app(_target)
                        if not _ok:
                            SystemActions.open_app(_target)
                        jarvis_say(f"Switched to {_target}, Boss.", Colors.CYAN)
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
                feedback = ActionExecutor.COMMAND_FEEDBACK["open"].format(app=target.capitalize()) if target else "Opening your request, Boss."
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
            feedback = ActionExecutor.COMMAND_FEEDBACK["play"].format(song=song_name) if song_name else "Playing your request, Boss."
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
