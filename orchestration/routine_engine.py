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
import difflib
from execution.action_executor import ActionExecutor

class RoutineEngine:
    """Manages named routines: create, persist, and execute multi-step command sequences.
    
    Implements proper CRUD operations with:
    - Structured storage (not raw strings)
    - Fuzzy matching for commands
    - Unique routine names (normalized)
    - Proper update vs create distinction
    """

    ROUTINES_FILE = "logs/routines.json"

    def __init__(self):
        self.routines: Dict[str, dict] = {}  # Changed to dict for structured storage
        self._load()

    # ==========================================================================
    # PERSISTENCE LAYER
    # ==========================================================================

    def _load(self):
        """Load routines from disk. Silently starts fresh if file is missing/corrupt."""
        if os.path.exists(self.ROUTINES_FILE):
            try:
                with open(self.ROUTINES_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    
                    # Migrate old format (list) to new format (dict with metadata)
                    self.routines = {}
                    for name, content in data.items():
                        if isinstance(content, list):
                            # Old format: just steps
                            self.routines[name] = {
                                "name": name,
                                "display_name": name.replace("_", " ").title(),
                                "steps": content,
                                "created": datetime.now().isoformat(),
                                "modified": datetime.now().isoformat()
                            }
                        else:
                            # New format: structured dict
                            # Ensure display_name exists
                            if "display_name" not in content:
                                content["display_name"] = content.get("name", name).replace("_", " ").title()
                            self.routines[name] = content
                    
                logging.debug(f"RoutineEngine: loaded {len(self.routines)} routine(s).")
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
            logging.debug(f"RoutineEngine: saved {len(self.routines)} routine(s).")
        except Exception as e:
            logging.error(f"RoutineEngine: failed to save routines — {e}")

    # ==========================================================================
    # CRUD OPERATIONS
    # ==========================================================================

    def _normalize_name(self, name: str) -> str:
        """Normalize routine name for consistent storage and lookup."""
        return name.lower().strip()

    def create(self, name: str, steps: list, overwrite: bool = False) -> tuple:
        """Create a new routine. Returns (success, message).
        
        Args:
            name: Routine name
            steps: List of {"cmd": str, "delay": float}
            overwrite: If True, overwrites existing routine
        
        Returns:
            (True, "created") or (False, "already exists")
        """
        key = self._normalize_name(name)
        
        # Check if routine already exists
        if key in self.routines and not overwrite:
            return False, "already exists"
        
        # Create structured routine object
        self.routines[key] = {
            "name": key,
            "display_name": name.title(),
            "steps": steps,
            "created": datetime.now().isoformat(),
            "modified": datetime.now().isoformat()
        }
        
        self._save()
        action = "updated" if overwrite else "created"
        logging.debug(f"RoutineEngine: {action} routine '{name}' with {len(steps)} step(s).")
        return True, action

    def read(self, name: str) -> Optional[dict]:
        """Read a routine by name. Returns routine dict or None."""
        key = self._normalize_name(name)
        return self.routines.get(key)

    def update(self, name: str, steps: list) -> tuple:
        """Update an existing routine. Returns (success, message).
        
        Returns:
            (True, "updated") if found and updated
            (False, "not found") if routine doesn't exist
        """
        key = self._normalize_name(name)
        
        if key not in self.routines:
            # Try fuzzy matching
            match = self._find_routine_fuzzy(name)
            if match:
                key = match
            else:
                return False, "not found"
        
        # Update existing routine
        self.routines[key]["steps"] = steps
        self.routines[key]["modified"] = datetime.now().isoformat()
        
        self._save()
        logging.debug(f"RoutineEngine: updated routine '{name}' with {len(steps)} step(s).")
        return True, "updated"

    def delete(self, name: str) -> tuple:
        """Delete a routine. Returns (success, message).
        
        Uses fuzzy matching to find the routine.
        
        Returns:
            (True, actual_name) if deleted
            (False, "not found") if not found
        """
        key = self._normalize_name(name)
        
        # Try exact match first
        if key in self.routines:
            actual_name = self.routines[key]["display_name"]
            del self.routines[key]
            self._save()
            logging.debug(f"RoutineEngine: deleted routine '{name}'.")
            return True, actual_name
        
        # Try fuzzy match
        match = self._find_routine_fuzzy(name)
        if match:
            actual_name = self.routines[match]["display_name"]
            del self.routines[match]
            self._save()
            logging.debug(f"RoutineEngine: deleted routine '{match}' (fuzzy matched from '{name}').")
            return True, actual_name
        
        return False, "not found"

    def list_routines(self) -> list:
        """Return list of routine names."""
        return [r.get("display_name", r.get("name", "Unknown")) for r in self.routines.values()]

    def exists(self, name: str) -> bool:
        """Check if a routine exists."""
        key = self._normalize_name(name)
        return key in self.routines

    # ==========================================================================
    # FUZZY MATCHING
    # ==========================================================================

    def _find_routine_fuzzy(self, query: str) -> Optional[str]:
        """Find routine using fuzzy matching. Returns normalized key or None."""
        if not self.routines:
            return None
        
        query_lower = query.lower().strip()
        routine_names = list(self.routines.keys())
        
        # Try fuzzy matching (60% similarity threshold)
        matches = difflib.get_close_matches(query_lower, routine_names, n=1, cutoff=0.6)
        
        if matches:
            return matches[0]
        
        return None

    # ==========================================================================
    # EXECUTION
    # ==========================================================================

    def execute(self, name: str, engine=None, memory=None) -> bool:
        """Execute a routine. Returns True if found, False otherwise.
        
        Uses engine.handle_command() so each step goes through the same
        manual-first → AI routing that a live user command would.
        Falls back to ActionExecutor.execute_manual() if no engine provided.
        Skips failed steps — never aborts the whole routine.
        """
        key = self._normalize_name(name)
        
        # Try exact match first
        routine = self.routines.get(key)
        
        # Try fuzzy match if exact fails
        if not routine:
            match = self._find_routine_fuzzy(name)
            if match:
                routine = self.routines[match]
            else:
                return False

        steps = routine.get("steps", [])
        display_name = routine.get("display_name", name.title())

        print()  # blank line before routine banner
        import jarvis
        jarvis.jarvis_say(f"Starting routine: {display_name}, Boss.", Colors.CYAN)

        for i, step in enumerate(steps, start=1):
            cmd   = step.get("cmd", "").strip()
            delay = float(step.get("delay", 1))

            if not cmd:
                continue

            # Guard against recursive routine calls
            if cmd.lower().startswith("activate"):
                print(f"  {Colors.YELLOW}Step {i}: Skipping nested routine call '{cmd}' to prevent recursion.{Colors.END}")
                logging.warning(f"RoutineEngine: skipped recursive 'activate' in step {i} of '{name}'.")
                continue

            print(f"  {Colors.YELLOW}Step {i}: {cmd.capitalize()}{Colors.END}")

            try:
                if engine is not None:
                    engine.handle_command(cmd)
                else:
                    ActionExecutor.execute_manual("General", cmd, memory=memory)
            except Exception as e:
                logging.warning(f"RoutineEngine: step {i} ('{cmd}') failed — {e}. Skipping.")
                print(f"  {Colors.RED}Step {i} failed, skipping.{Colors.END}")

            if delay > 0:
                time.sleep(delay)

        import jarvis
        jarvis.jarvis_say("Routine completed, Boss.", Colors.GREEN)
        print()  # blank line for spacing
        return True

    # ==========================================================================
    # SMART EDITING (Step-level operations)
    # ==========================================================================

    def _find_best_match(self, steps: list, query: str) -> Optional[int]:
        """Find best matching step using fuzzy matching.
        Returns the index of the best match, or None if no good match found.
        """
        if not steps:
            return None
        
        commands = [step["cmd"].lower() for step in steps]
        query_lower = query.lower()
        
        matches = difflib.get_close_matches(query_lower, commands, n=1, cutoff=0.4)
        
        if matches:
            return commands.index(matches[0])
        return None

    def remove_step_by_text(self, name: str, query: str) -> Tuple[bool, str]:
        """Remove a step from a routine using fuzzy text matching.
        Returns (success, message) tuple.
        """
        key = self._normalize_name(name)
        
        # Try fuzzy match if exact key not found
        if key not in self.routines:
            match = self._find_routine_fuzzy(name)
            if match:
                key = match
            else:
                return False, "Routine not found"
        
        routine = self.routines[key]
        steps = routine.get("steps", [])
        
        idx = self._find_best_match(steps, query)
        if idx is None:
            return False, "No matching step found"
        
        removed = steps.pop(idx)
        routine["modified"] = datetime.now().isoformat()
        self._save()
        return True, removed["cmd"]

    def update_step_by_text(self, name: str, old_query: str, new_cmd: str) -> Tuple[bool, str]:
        """Update a step in a routine using fuzzy text matching.
        Returns (success, message) tuple.
        """
        key = self._normalize_name(name)
        
        # Try fuzzy match if exact key not found
        if key not in self.routines:
            match = self._find_routine_fuzzy(name)
            if match:
                key = match
            else:
                return False, "Routine not found"
        
        routine = self.routines[key]
        steps = routine.get("steps", [])
        
        idx = self._find_best_match(steps, old_query)
        if idx is None:
            return False, "No matching step found"
        
        steps[idx]["cmd"] = new_cmd
        routine["modified"] = datetime.now().isoformat()
        self._save()
        return True, new_cmd

    def add_step_by_text(self, name: str, cmd: str) -> Tuple[bool, str]:
        """Add a new step to an existing routine.
        Returns (success, message) tuple.
        """
        key = self._normalize_name(name)
        
        # Try fuzzy match if exact key not found
        if key not in self.routines:
            match = self._find_routine_fuzzy(name)
            if match:
                key = match
            else:
                return False, "Routine not found"
        
        routine = self.routines[key]
        steps = routine.get("steps", [])
        steps.append({"cmd": cmd, "delay": 1})
        routine["modified"] = datetime.now().isoformat()
        self._save()
        return True, cmd

    def handle_cli_command(self, command: str, engine) -> bool:
        """Parse and execute a routine-related command.
        
        Returns True if the command was routine-related and handled, False otherwise.
        """
        import re
        import jarvis
        from utilities.colors import Colors
        from utilities.logger import JarvisLogger

        cmd_lower = command.lower().strip()

        if cmd_lower.startswith("set routine"):
            routine_name = cmd_lower.replace("set routine", "").strip()
            if not routine_name:
                jarvis.jarvis_say("Please give the routine a name. Example: set routine work mode", Colors.YELLOW)
                return True
            
            # Check if routine already exists
            if self.exists(routine_name):
                jarvis.jarvis_say(f"Routine '{routine_name.title()}' already exists. Use 'update routine {routine_name}' to modify it.", Colors.YELLOW)
                return True

            jarvis.jarvis_say(f"Creating routine '{routine_name.title()}'. Enter commands one by one. Type done when finished.", Colors.CYAN)
            print(f"        Type {Colors.BOLD}'done'{Colors.END}{Colors.CYAN} when finished.{Colors.END}")

            steps = []
            step_num = 1
            while True:
                raw = jarvis.live_input(f"  {Colors.YELLOW}Step {step_num} > {Colors.END}").strip()
                if not raw:
                    continue
                if raw.lower() == "done":
                    break
                steps.append({"cmd": raw, "delay": 1})
                print(f"  {Colors.GREEN}✓ Added: {raw}{Colors.END}")
                step_num += 1

            if steps:
                success, message = self.create(routine_name, steps, overwrite=False)
                if success:
                    jarvis.jarvis_say(f"Routine '{routine_name.title()}' created with {len(steps)} step(s), Boss.", Colors.GREEN)
                    JarvisLogger.log_action({"intent": "set_routine", "name": routine_name, "steps": len(steps), "success": True})
                else:
                    jarvis.jarvis_say(f"Could not create routine: {message}", Colors.RED)
            else:
                jarvis.jarvis_say("No steps recorded. Routine not saved.", Colors.YELLOW)
            return True

        if cmd_lower.startswith("activate"):
            routine_name = cmd_lower.replace("activate", "").strip()
            if not routine_name:
                names = self.list_routines()
                if names:
                    jarvis.jarvis_say(f"Available routines: {', '.join(names)}", Colors.CYAN)
                else:
                    jarvis.jarvis_say("No routines saved yet, Boss.", Colors.YELLOW)
                return True

            found = self.execute(routine_name, engine=engine, memory=engine.memory)
            if not found:
                jarvis.jarvis_say(f"No routine named '{routine_name.title()}' found, Boss.", Colors.RED)
                names = self.list_routines()
                if names:
                    jarvis.jarvis_say(f"Available routines: {', '.join(names)}", Colors.CYAN)
            JarvisLogger.log_action({"intent": "activate_routine", "name": routine_name, "success": found})
            return True

        if cmd_lower.startswith("list routines"):
            names = self.list_routines()
            if names:
                jarvis.jarvis_say("Saved routines:", Colors.CYAN)
                for n in names:
                    routine = self.read(n)
                    if routine:
                        steps = routine.get("steps", [])
                        print(f"  {Colors.YELLOW}• {n}{Colors.END} — {len(steps)} step(s)")
            else:
                jarvis.jarvis_say("No routines saved yet, Boss.", Colors.YELLOW)
            return True

        if cmd_lower.startswith("delete routine") or cmd_lower.startswith("remove routine"):
            routine_name = cmd_lower.replace("delete routine", "").replace("remove routine", "").strip()
            if not routine_name:
                jarvis.jarvis_say("Please specify which routine to delete.", Colors.YELLOW)
                return True
            
            success, message = self.delete(routine_name)
            if success:
                jarvis.jarvis_say(f"Routine '{message}' deleted successfully, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "delete_routine", "name": routine_name, "success": True})
            else:
                jarvis.jarvis_say(f"No routine named '{routine_name.title()}' found, Boss.", Colors.RED)
                names = self.list_routines()
                if names:
                    jarvis.jarvis_say(f"Available routines: {', '.join(names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "delete_routine", "name": routine_name, "success": False})
            return True

        # -- Routine editing (fuzzy matching) ----------------------------------
        remove_pattern = r'remove\s+"([^"]+)"\s+from\s+(?:routine\s+)?(.+)'
        remove_match = re.search(remove_pattern, cmd_lower)
        if remove_match:
            query = remove_match.group(1).strip()
            routine_name = remove_match.group(2).strip()
            
            success, message = self.remove_step_by_text(routine_name, query)
            if success:
                jarvis.jarvis_say(f"Removed step '{message}' from {routine_name.title()}, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "remove_step", "routine": routine_name, "step": message, "success": True})
            else:
                jarvis.jarvis_say(f"Could not remove step: {message}", Colors.RED)
                if message == "Routine not found":
                    names = self.list_routines()
                    if names:
                        jarvis.jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "remove_step", "routine": routine_name, "success": False})
            return True

        update_pattern = r'update\s+"([^"]+)"\s+to\s+"([^"]+)"\s+in\s+(?:routine\s+)?(.+)'
        update_match = re.search(update_pattern, cmd_lower)
        if update_match:
            old_query = update_match.group(1).strip()
            new_cmd = update_match.group(2).strip()
            routine_name = update_match.group(3).strip()
            
            success, message = self.update_step_by_text(routine_name, old_query, new_cmd)
            if success:
                jarvis.jarvis_say(f"Updated step to '{message}' in {routine_name.title()}, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "update_step", "routine": routine_name, "new_cmd": message, "success": True})
            else:
                jarvis.jarvis_say(f"Could not update step: {message}", Colors.RED)
                if message == "Routine not found":
                    names = self.list_routines()
                    if names:
                        jarvis.jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "update_step", "routine": routine_name, "success": False})
            return True

        add_pattern = r'add\s+"([^"]+)"\s+to\s+(?:routine\s+)?(.+)'
        add_match = re.search(add_pattern, cmd_lower)
        if add_match:
            new_cmd = add_match.group(1).strip()
            routine_name = add_match.group(2).strip()
            
            success, message = self.add_step_by_text(routine_name, new_cmd)
            if success:
                jarvis.jarvis_say(f"Added new step '{message}' to {routine_name.title()}, Boss.", Colors.GREEN)
                JarvisLogger.log_action({"intent": "add_step", "routine": routine_name, "step": message, "success": True})
            else:
                jarvis.jarvis_say(f"Could not add step: {message}", Colors.RED)
                if message == "Routine not found":
                    names = self.list_routines()
                    if names:
                        jarvis.jarvis_say(f"Available routines: {', '.join(n.title() for n in names)}", Colors.CYAN)
                JarvisLogger.log_action({"intent": "add_step", "routine": routine_name, "success": False})
            return True

        return False

