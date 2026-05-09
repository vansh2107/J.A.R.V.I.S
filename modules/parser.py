import re
import difflib

# Constants (re-defined or imported from a config/constants file)
SUPPORTED_BROWSERS  = ["chrome", "brave", "edge", "msedge", "firefox"]
SUPPORTED_PLATFORMS = ["youtube", "spotify"]

class CommandParser:
    """Extracts clean intent from natural language commands."""
    
    BROWSERS = SUPPORTED_BROWSERS
    PLATFORMS = SUPPORTED_PLATFORMS
    
    @staticmethod
    def is_url(text: str) -> bool:
        """Fuzzy check if text is a URL or file path."""
        text = text.lower().strip()
        if text.startswith(("http://", "https://", "www.", "c:\\", "d:\\")):
            return True
        if any(ext in text for ext in [".com", ".org", ".net", ".io", ".edu", ".py", ".exe", ".docx", ".pdf"]):
            return True
        return False

    @staticmethod
    def parse_open(command: str) -> dict:
        cmd = command.strip()
        cmd_lower = cmd.lower()
        
        for verb in ("open", "launch", "start"):
            if cmd_lower.startswith(verb):
                cmd = cmd[len(verb):].strip()
                cmd_lower = cmd.lower()
                break
        
        skip_files = False
        app_keywords = [" app", " application", " website", " site", " web app"]
        for keyword in app_keywords:
            if keyword in cmd_lower:
                skip_files = True
                idx = cmd_lower.find(keyword)
                if idx != -1:
                    cmd_lower = cmd_lower[:idx] + cmd_lower[idx+len(keyword):]
                    cmd = cmd[:idx] + cmd[idx+len(keyword):]
                break
        
        browser = None
        force_browser = False
        
        for b in CommandParser.BROWSERS:
            patterns = [f"on {b}", f"in {b}", f"using {b}", f"with {b}"]
            for pattern in patterns:
                if pattern in cmd_lower:
                    browser = b
                    force_browser = True
                    skip_files = True
                    cmd_lower = cmd_lower.replace(pattern, "")
                    cmd = cmd[:len(cmd_lower)]
                    break
            if browser:
                break
        
        if not CommandParser.is_url(cmd_lower):
            for noise in ["in browser", "on browser", "on web", "online", "locally"]:
                cmd_lower = cmd_lower.replace(noise, "")
                cmd = cmd[:len(cmd_lower)]
            
            if cmd_lower.endswith(" on"):
                cmd_lower = cmd_lower[:-3]
                cmd = cmd[:-3]
        
        app = cmd.strip()
        
        return {
            "app": app,
            "browser": browser,
            "force_browser": force_browser,
            "skip_files": skip_files
        }
    
    @staticmethod
    def parse_play(command: str) -> dict:
        cmd_lower = command.lower().strip()
        if cmd_lower.startswith("play"):
            cmd_lower = cmd_lower[4:].strip()
        
        platform = None
        for p in CommandParser.PLATFORMS:
            if f"on {p}" in cmd_lower:
                platform = p
                cmd_lower = cmd_lower.replace(f"on {p}", "")
                break
        
        browser = None
        for b in CommandParser.BROWSERS:
            patterns = [f"on {b}", f"in {b}", f"using {b}"]
            for pattern in patterns:
                if pattern in cmd_lower:
                    browser = b
                    cmd_lower = cmd_lower.replace(pattern, "")
                    break
            if browser:
                break
        
        query = cmd_lower.strip()
        return {"query": query, "platform": platform, "browser": browser}

    @staticmethod
    def parse_whatsapp(command: str) -> dict:
        cmd = command.strip()
        cmd_lower = cmd.lower()
        target = ""
        message = ""

        m = re.search(
            r'(?:reply to|send(?:\s+\w+)?\s+to|message)\s+(.+?)\s+(?:on\s+)?whatsapp\s+that\s+(.+)',
            cmd_lower
        )
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        m = re.search(r'whatsapp\s+(.+?)\s+that\s+(.+)', cmd_lower)
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        m = re.search(r'reply to\s+(.+?)\s+that\s+(.+)', cmd_lower)
        if m:
            target  = m.group(1).strip()
            message = m.group(2).strip()
            msg_start = cmd_lower.find(message)
            if msg_start != -1:
                message = cmd[msg_start:msg_start + len(message)]
            return {"target": target, "message": message, "valid": bool(target and message)}

        return {"target": "", "message": "", "valid": False}
