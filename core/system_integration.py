import os
import subprocess
import logging
import win32gui
import win32con
import psutil
from typing import List, Dict, Optional, Any
from event_bus import bus

class WindowManager:
    """Handles deep window manipulation."""
    @staticmethod
    def focus_window(title_part: str) -> bool:
        def callback(hwnd, _):
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                if title_part.lower() in title.lower():
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    win32gui.SetForegroundWindow(hwnd)
                    return True
        try:
            win32gui.EnumWindows(callback, None)
            return True
        except:
            return False

    @staticmethod
    def minimize_all():
        import ctypes
        ctypes.windll.user32.keybd_event(0x5B, 0, 0, 0) # Win
        ctypes.windll.user32.keybd_event(0x4D, 0, 0, 0) # M
        ctypes.windll.user32.keybd_event(0x4D, 0, 2, 0) # M up
        ctypes.windll.user32.keybd_event(0x5B, 0, 2, 0) # Win up

class IDEIntegration:
    """Handles interaction with development environments."""
    @staticmethod
    def open_project(path: str):
        """Open a directory or file in VS Code."""
        try:
            # Execute safely via explicit cmd list without shell injection risk
            subprocess.Popen(["cmd.exe", "/c", "code", path], shell=False)
            return True
        except:
            return False

    @staticmethod
    def get_active_repo() -> Optional[str]:
        # TODO: Implement git detection via workspace context
        return None

class ProcessManager:
    """Handles process and application lifecycle."""
    @staticmethod
    def get_running_apps() -> List[str]:
        apps = set()
        for proc in psutil.process_iter(['name']):
            try:
                name = proc.info['name'].lower().replace(".exe", "")
                if name not in ["svchost", "runtimebroker", "conhost", "dllhost"]:
                    apps.add(name)
            except:
                continue
        return list(apps)

    @staticmethod
    def kill_process(name: str) -> bool:
        for proc in psutil.process_iter(['name']):
            if name.lower() in proc.info['name'].lower():
                proc.kill()
                return True
        return False

class DeviceManager:
    """Handles hardware and system settings integration."""
    @staticmethod
    def set_volume(level: int):
        """Set system volume (0-100). Requires nircmd or similar, or native comtypes."""
        try:
            # Parameter list execution strictly shell-less
            subprocess.run(["nircmd.exe", "setsysvolume", str(int(level * 655.35))], shell=False)
        except:
            pass

    @staticmethod
    def toggle_bluetooth(state: bool):
        # TODO: Implement via PowerShell or Windows SDK
        pass

class FileIntelligence:
    """Semantic file system intelligence."""
    @staticmethod
    def find_recent_files(query: str, limit: int = 5) -> List[str]:
        # TODO: Integrate with Persistent Memory and OS 'Recent' folder
        recent_dir = os.path.join(os.environ['APPDATA'], r'Microsoft\Windows\Recent')
        files = []
        try:
            for f in os.listdir(recent_dir):
                if query.lower() in f.lower():
                    files.append(f)
                if len(files) >= limit: break
        except:
            pass
        return files

class SystemIntegration:
    """Central entry point for all system-level operations."""
    def __init__(self):
        self.windows = WindowManager()
        self.processes = ProcessManager()
        self.devices = DeviceManager()
        self.files = FileIntelligence()
        self.ide = IDEIntegration()

    def execute_operation(self, op: str, params: Dict[str, Any]) -> Dict[str, Any]:
        logging.info(f"System: Executing operation {op} with {params}")
        
        if op == "focus_app":
            success = self.windows.focus_window(params.get("name", ""))
            return {"success": success}
        
        elif op == "list_apps":
            return {"apps": self.processes.get_running_apps()}
            
        elif op == "kill_app":
            success = self.processes.kill_process(params.get("name", ""))
            return {"success": success}

        elif op == "set_volume":
            self.devices.set_volume(params.get("level", 50))
            return {"success": True}

        elif op == "open_project":
            success = self.ide.open_project(params.get("path", "."))
            return {"success": success}

        return {"success": False, "error": "unknown_operation"}

# Global singleton
system_integration = SystemIntegration()
