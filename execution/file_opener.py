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

class FileOpener:
    """Scans user directories and drives for files and folders. Call once at startup."""
    
    # Common user folders
    KNOWN_FOLDERS = {
        "desktop": os.path.expandvars(r"%USERPROFILE%\Desktop"),
        "documents": os.path.expandvars(r"%USERPROFILE%\Documents"),
        "downloads": os.path.expandvars(r"%USERPROFILE%\Downloads"),
        "pictures": os.path.expandvars(r"%USERPROFILE%\Pictures"),
        "videos": os.path.expandvars(r"%USERPROFILE%\Videos"),
        "music": os.path.expandvars(r"%USERPROFILE%\Music"),
    }
    
    # Words to strip from queries
    FILLER_WORDS = {"my", "the", "a", "an", "file", "document", "folder", "open", "launch"}
    
    # Populated once at startup
    _cache: Dict[str, List[Tuple[str, float]]] = {}  # filename_lower → [(full_path, mtime), ...]
    _built = False
    _scanning = False
    
    @classmethod
    def build(cls):
        """Scan user directories and drives in background thread."""
        if cls._built or cls._scanning:
            return
        cls._scanning = True
        
        def _scan():
            try:
                logging.debug("FileOpener: scanning user directories and drives...")
            
                # Scan user directories
                user_dirs = [
                    os.path.expandvars(r"%USERPROFILE%\Desktop"),
                    os.path.expandvars(r"%USERPROFILE%\Documents"),
                    os.path.expandvars(r"%USERPROFILE%\Downloads"),
                    os.path.expandvars(r"%USERPROFILE%\Pictures"),
                    os.path.expandvars(r"%USERPROFILE%\Videos"),
                    os.path.expandvars(r"%USERPROFILE%\Music"),
                    os.path.expandvars(r"%USERPROFILE%"),
                ]
            
                found = 0
                for base_dir in user_dirs:
                    if not os.path.isdir(base_dir):
                        continue
                    found += cls._scan_directory(base_dir, max_depth=5)
            
                # Scan all available drives (C:, D:, E:, etc.) - root level only
                import string
                for drive_letter in string.ascii_uppercase:
                    drive = f"{drive_letter}:\\"
                    if os.path.exists(drive):
                        # Only scan root level of drives (not C:\Windows, etc.)
                        try:
                            for item in os.listdir(drive):
                                item_path = os.path.join(drive, item)
                                # Skip system directories
                                if item.lower() in ("windows", "program files", "program files (x86)", 
                                                  "programdata", "$recycle.bin", "system volume information"):
                                    continue
                                if item.startswith("$"):
                                    continue
                            
                                if os.path.isdir(item_path):
                                    # Scan user-created folders on drive root
                                    found += cls._scan_directory(item_path, max_depth=3)
                        except (PermissionError, OSError):
                            continue
            
                cls._built = True
                logging.debug(f"FileOpener: indexed {found} files and folders.")
            finally:
                cls._scanning = False
        
        # Run in background thread
        threading.Thread(target=_scan, daemon=True).start()
    
    @classmethod
    def _scan_directory(cls, directory: str, max_depth: int, current_depth: int = 0) -> int:
        """Recursively scan directory up to max_depth."""
        if current_depth >= max_depth:
            return 0
        
        found = 0
        try:
            for item in os.listdir(directory):
                # Skip hidden/system items
                if item.startswith(".") or item.startswith("$"):
                    continue
                
                item_path = os.path.join(directory, item)
                
                try:
                    # Get modification time
                    mtime = os.path.getmtime(item_path)
                    
                    if os.path.isfile(item_path):
                        # Skip executable files (handled by LocalAppCache)
                        if item.lower().endswith((".exe", ".dll", ".sys", ".bat", ".msi")):
                            continue
                        
                        # Index by filename (with and without extension)
                        filename = item.lower()
                        stem = os.path.splitext(filename)[0]
                        
                        # Add to cache
                        if filename not in cls._cache:
                            cls._cache[filename] = []
                        cls._cache[filename].append((item_path, mtime))
                        
                        if stem != filename:
                            if stem not in cls._cache:
                                cls._cache[stem] = []
                            cls._cache[stem].append((item_path, mtime))
                        
                        found += 1
                    
                    elif os.path.isdir(item_path):
                        # Index folder by name
                        folder_name = item.lower()
                        if folder_name not in cls._cache:
                            cls._cache[folder_name] = []
                        cls._cache[folder_name].append((item_path, mtime))
                        found += 1
                        
                        # Recurse into subdirectory
                        found += cls._scan_directory(item_path, max_depth, current_depth + 1)
                
                except (PermissionError, OSError):
                    continue
        
        except (PermissionError, OSError):
            pass
        
        return found
    
    @classmethod
    def _normalize_query(cls, query: str) -> str:
        """Remove filler words and normalize query."""
        words = query.lower().split()
        filtered = [w for w in words if w not in cls.FILLER_WORDS]
        return " ".join(filtered) if filtered else query.lower()
    
    @classmethod
    def find(cls, query: str) -> Optional[Tuple[str, int]]:
        """
        Find file or folder matching query.
        Returns: (full_path, match_count) or None
        """
        from execution.system_actions import SystemActions
        # Never match queries that look like URLs or domain names
        # e.g. "lovable.dev", "github.com", "example.co.in"
        if SystemActions.is_url(query.lower().strip()):
            return None

        if not cls._built:
            # If not built yet, try to find in known folders
            return cls._find_known_folder(query)
        
        # Check for known folders first
        folder_result = cls._find_known_folder(query)
        if folder_result:
            return folder_result
        
        # Check for drive letters (e.g., "d drive", "e drive")
        drive_result = cls._find_drive(query)
        if drive_result:
            return drive_result
        
        # Normalize query
        normalized = cls._normalize_query(query)

        # ── Exact cache hit ───────────────────────────────────────────────────
        if normalized in cls._cache:
            matches = cls._cache[normalized]
            matches.sort(key=lambda x: x[1], reverse=True)
            return (matches[0][0], len(matches))

        # ── Extension hint: "jarvis docx" → "jarvis.docx" ────────────────────
        parts = normalized.split()
        if len(parts) >= 2:
            potential_ext = parts[-1]
            if len(potential_ext) <= 5 and not potential_ext.startswith("."):
                ext_query = ".".join(parts[:-1]) + "." + potential_ext
                if ext_query in cls._cache:
                    matches = cls._cache[ext_query]
                    matches.sort(key=lambda x: x[1], reverse=True)
                    return (matches[0][0], len(matches))

        # ── Synchronous filesystem search for exact filename queries ──────────
        # Handles the case where the background index isn't built yet,
        # or the file exists but wasn't indexed (e.g. very deep path).
        # Only runs when the query looks like a specific filename (has a dot).
        if "." in normalized and " " not in normalized:
            found_path = cls._sync_find_exact(normalized)
            if found_path:
                return (found_path, 1)

        # ── Fuzzy search across all cached files ──────────────────────────────
        best_match = None
        best_score = 0
        match_count = 0

        for cached_name, paths in cls._cache.items():
            if normalized in cached_name:
                score = 1.0  # substring match
            else:
                score = difflib.SequenceMatcher(None, normalized, cached_name).ratio()

            if score > best_score and score >= 0.6:
                best_score = score
                paths.sort(key=lambda x: x[1], reverse=True)
                best_match = paths[0][0]
                match_count = len(paths)

        if best_match:
            return (best_match, match_count)

        return None

    @classmethod
    def _sync_find_exact(cls, filename: str) -> Optional[str]:
        """
        Synchronous exact-filename search across user directories.
        Used as a fallback when the background index isn't ready yet,
        or when the user asks for a specific file by name (e.g. 'jarvis.docx').
        Returns the most recently modified match, or None.
        """
        search_dirs = [
            os.path.expandvars(r"%USERPROFILE%\Desktop"),
            os.path.expandvars(r"%USERPROFILE%\Documents"),
            os.path.expandvars(r"%USERPROFILE%\Downloads"),
            os.path.expandvars(r"%USERPROFILE%\Pictures"),
            os.path.expandvars(r"%USERPROFILE%\Videos"),
            os.path.expandvars(r"%USERPROFILE%\Music"),
            os.path.expandvars(r"%USERPROFILE%"),
        ]
        candidates: list = []
        for base in search_dirs:
            if not os.path.isdir(base):
                continue
            try:
                for root, dirs, files in os.walk(base):
                    # Skip hidden / system dirs
                    dirs[:] = [d for d in dirs if not d.startswith(".") and not d.startswith("$")]
                    for f in files:
                        if f.lower() == filename:
                            full = os.path.join(root, f)
                            try:
                                candidates.append((full, os.path.getmtime(full)))
                            except OSError:
                                pass
            except (PermissionError, OSError):
                continue
        if candidates:
            candidates.sort(key=lambda x: x[1], reverse=True)
            return candidates[0][0]
        return None

    @classmethod
    def _find_known_folder(cls, query: str) -> Optional[Tuple[str, int]]:
        """Check if query matches a known folder."""
        q = query.lower().strip()
        
        # Direct folder name match
        if q in cls.KNOWN_FOLDERS:
            path = cls.KNOWN_FOLDERS[q]
            if os.path.exists(path):
                return (path, 1)
        
        # Fuzzy match on folder names
        for folder_name, folder_path in cls.KNOWN_FOLDERS.items():
            if folder_name in q or q in folder_name:
                if os.path.exists(folder_path):
                    return (folder_path, 1)
        
        return None
    
    @classmethod
    def _find_drive(cls, query: str) -> Optional[Tuple[str, int]]:
        """Check if query is a drive letter."""
        q = query.lower().strip()
        
        # Match patterns like "d drive", "e drive", "d:", "e:"
        match = re.search(r'\b([a-z])(?:\s*drive|:)?\b', q)
        if match:
            drive_letter = match.group(1).upper()
            drive_path = f"{drive_letter}:\\"
            if os.path.exists(drive_path):
                return (drive_path, 1)
        
        return None
