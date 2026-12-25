"""Deterministic command classification for AI-routed input.

The AI intent router is the flexible classifier, but it must never be the
final word on whether something is a command: when it is degraded, rate
limited or simply wrong it returns type "chat" (or "fallback") and an
actionable request would be answered as conversation.

`classify_command(text)` is a conservative, offline second opinion. It only
claims a request when the phrasing is unambiguously imperative (an action verb
plus a target), so genuine conversation ("what is a black hole", "hi jarvis")
is never converted into a command. jarvis.py uses it at two points:

  1. before the search intercept, so "find my file report.pdf" is not turned
     into a web search;
  2. after the AI router, to rescue a chat/fallback answer for command-shaped
     input and dispatch it to the execution layer instead.
"""

from __future__ import annotations

import os
import re
from typing import Dict, Optional

# Verbs that, at the start of a sentence, express a request to do something.
_IMPERATIVE_VERBS = (
    "read", "check", "draft", "compose", "write", "send", "reply", "schedule",
    "book", "set up", "add", "create", "make", "remind", "play", "pause",
    "resume", "skip", "next", "previous", "open", "close", "launch", "start",
    "mute", "unmute", "increase", "decrease", "set", "take", "translate",
    "analyze", "search", "find", "show", "list", "delete", "remove", "update",
    "rename", "move", "copy", "download", "upload", "lock", "shutdown", "sleep",
    "go to", "switch to", "stop", "prev", "volume", "raise", "lower", "reduce",
    "shut", "power", "silence", "focus", "minimize", "minimise", "maximize",
    "maximise", "restore", "type", "write", "press", "hit", "scroll", "tab",
    "locate", "look", "window", "tabs", "desktop", "turn", "bump", "crank",
    "drop", "hit",
)

# A greeting or a question is conversation even if it contains a verb.
_CHAT_OPENERS = (
    "hi", "hello", "hey", "yo", "good morning", "good evening", "thanks",
    "thank you", "who are you", "what is", "what's", "whats", "how do i",
    "how does", "why", "tell me about", "explain",
)

_POLITE_PREFIX = re.compile(
    r"^(?:(?:hey|hi|ok|okay)\s+jarvis[, ]+|jarvis[, ]+|please\s+|"
    r"(?:can|could|would|will)\s+you\s+(?:please\s+)?)+",
    re.I,
)

# Volume: "decrease the volume", "turn up the volume", "lower it", "volume 30".
# Natural speech adds articles and synonyms the old anchored regex missed, so
# "decrease the volume" fell through to the AI and got steps instead of action.
# UP and DOWN are checked separately and DOWN is tried first: "turn it down"
# must never be claimed by the UP pattern.
_VOL_NOUN = r"(?:volume|sound|audio|it|music)"
_VOL_UP_RE = re.compile(
    rf"^(?:increase|raise|bump(?:\s+up)?|crank(?:\s+up)?)\s+(?:the\s+|my\s+)?{_VOL_NOUN}"
    rf"(?:\s+(?:up|a\s+bit|a\s+little|please))?"
    rf"|^turn\s+(?:the\s+|my\s+)?(?:up\s+)?{_VOL_NOUN}\s+up$"
    rf"|^turn\s+up\s+(?:the\s+|my\s+)?{_VOL_NOUN}$"
    rf"|^(?:volume|sound)\s+up$"
)
_VOL_DOWN_RE = re.compile(
    rf"^(?:decrease|lower|reduce|drop|bump\s+down)\s+(?:the\s+|my\s+)?{_VOL_NOUN}"
    rf"(?:\s+(?:down|a\s+bit|a\s+little|please))?"
    rf"|^turn\s+(?:the\s+|my\s+)?(?:down\s+)?{_VOL_NOUN}\s+down$"
    rf"|^turn\s+down\s+(?:the\s+|my\s+)?{_VOL_NOUN}$"
    rf"|^(?:volume|sound)\s+down$"
)
_VOL_SET_RE = re.compile(
    r"^(?:set\s+)?(?:the\s+)?(?:volume|sound|audio)\s*(?:to|=|at)?\s*(\d{1,3})\s*%?$"
)

_GOOGLE_PATTERNS = (
    (re.compile(r"\b(e-?mails?|mails?|inbox)\b"), "read_email"),
    (re.compile(r"\b(meeting|event|appointment)\b"), "schedule_event"),
    (re.compile(r"\b(tasks?|to-?do)\b"), "add_task"),
)

_WHATSAPP_RE = re.compile(r"\b(whatsapp|message\s+\w+|reply\s+to\s+)")
_PLAY_RE = re.compile(r"^play\s+(.+)$")
_MEDIA_RE = re.compile(r"^(pause|resume|stop|skip|next|previous|prev)\b(?:\s+(?:this|the)?\s*(?:music|song|video|track|playback|media))?$")
_OPEN_RE = re.compile(r"^(open|launch|start)\s+(.+)$")
_CLOSE_RE = re.compile(r"^close\s+(.+)$")
_FOCUS_RE = re.compile(r"^(go to|switch to|focus on|focus)\s+(.+)$")
_SCREENSHOT_RE = re.compile(r"^(take\s+(?:a\s+)?screenshot|screenshot|capture\s+(?:the\s+)?screen|capture\s+screenshot)\b")
_TRANSLATE_RE = re.compile(r"^translate\s+(.+?)\s+(?:to|into|in)\s+([a-zA-Z\-]+)")
_VOLUME_RE = re.compile(r"^(volume\s+(?:up|down)|increase\s+volume|decrease\s+volume|raise\s+volume|lower\s+volume|reduce\s+volume|set\s+volume|mute|unmute)\b")
_LOCK_RE = re.compile(r"^(lock|lock the (?:system|computer|pc|screen|workstation)|sleep|go to sleep|shutdown|shut down|power off)\b")
# Browser tab control: "open 2nd tab", "new tab", "next tab", "close this tab".
_TAB_RE = re.compile(
    r"^(?:open|close|switch to|go to|show)\s+(?:a\s+|the\s+)?"
    r"(?:"
    r"(?:new|another|fresh|next|previous|prev|last)\s+(?:browser\s+)?tab"
    r"|(?:\d+|[a-z0-9]+(?:st|nd|rd|th))\s+tab"
    r"|(?:this|current)\s+tab"
    r"|tab(?:\s+\d+)?"
    # "close the tab in brave": a tab is a tab whatever browser it is in.
    r")(?:\s+(?:in|on|of)\s+[a-z0-9 ]+)?$"
    r"|^(?:next|previous|prev)\s+tab$"
)
# Window management: "minimize all windows", "maximize window", "show desktop".
_WINDOW_RE = re.compile(
    r"^(?:(minimi[sz]e|maximi[sz]e|restore|show)\s+"
    r"(?:(?:all|the|this|current|every)\s+)*"
    r"(?:windows?|desktop|screen|apps?|applications?))$"
)
# Targeted window management: "minimize brave", "maximize chrome".
_WINDOW_TARGET_RE = re.compile(r"^(minimi[sz]e|maximi[sz]e|restore)\s+(.+)$")
# Literal keyboard input: "type hello world", "press enter", "scroll down".
_KEYS_RE = re.compile(r"^(type)\s+(.+)$")
_SEQ_KEYS_RE = re.compile(r"^(?:press|hit)\s+(enter|escape|esc|space|tab|backspace|delete)$")
_SCROLL_RE = re.compile(r"^scroll\s+(up|down)$")
# Private connected-account lookups. These claim the request BEFORE generic
# search/file branches: "find Raj's email address in my contacts" is a Google
# Contacts request and must NEVER fall through to public web search or to a
# local file/app handler.
_CONTACTS_RE = re.compile(
    r"^(?:find|search|look\s*up|look\s+up|check|get|show)\s+"
    r"(?:.+?)\s+(?:email|e-?mail|phone|number|contact)\s+(?:address|id)?\s*"
    r"(?:in|from|on|of)\s+(?:my\s+|the\s+)?(?:google\s+)?(?:contacts|address\s*book)\b"
    r"|^(?:check|search|look\s*up|look\s+up|find)\s+(?:my\s+|the\s+)?(?:google\s+)?contacts\b"
    # "find Raj's phone number" / "find priya's number": a bare possessive
    # person name plus a contact attribute is a contacts lookup, never a web
    # search (public search cannot see a private address book anyway).
    r"|^(?:find|search|look\s*up|look\s+up|check|get|show)\s+[a-z]+(?:'s|s\b)\s+"
    r"(?:email|e-?mail|phone|number|contact)\s*(?:address|id)?\b"
)
_CONTACTS_NAME_RE = re.compile(
    r"^(?:find|search|look\s*up|look\s+up|check|get|show)\s+(.+?)\s+"
    r"(?:'s|s\b|'s\b)?\s*(?:email|e-?mail|phone|number)\s*(?:address|id)?\b",
    re.I,
)
_DRIVE_RE = re.compile(
    r"^(?:find|search|look\s*for|check|show|get)\s+(?:me\s+)?(?:an?\s+|the\s+|my\s+)?(.+?)"
    r"\s+(?:in|on|from)\s+(?:my\s+|the\s+)?(?:google\s+)?drive\b"
    r"|^(?:google\s+)?drive\s+(?:search|find|show)\s+(.+)$"
)
# Local system diagnostics: "check my computer's health", "look up my PC health".
# Deliberately loose: a health/status request about this machine must never be
# answered with public web search.
_LOCAL_HEALTH_RE = re.compile(
    r"\b(?:system|computer|pc|machine|laptop|device)\b[\s\S]*"
    r"\b(?:health|status|diagnostics?|performance)\b"
    r"|\b(?:health|status|diagnostics?|performance)\b[\s\S]*"
    r"\b(?:system|computer|pc|machine|laptop|device)\b"
)
# "open Google and search for FastAPI tutorials": a browser search workflow,
# never a local app or file named after the whole phrase.
_WEB_SEARCH_RE = re.compile(
    r"^(?:open|go\s+to|launch)\s+(google|bing|duckduckgo)\b[\s,]*"
    r"(?:please\s+)?(?:and\s+|then\s+|,?\s*)?"
    r"(?:search\s*(?:for\s*|on\s*)?|look\s*up\s+)?(.+)$"
)
# Weather: "what's the weather in Mumbai", "check the weather in Delhi".
# The location may be absent; the capability then asks instead of guessing.
_WEATHER_RE = re.compile(
    r"^(?:what(?:'s|\s+is)|check|get|show|tell\s+me|whats|how(?:'s|\s+is))?\s*"
    r"(?:the\s+)?(?:weather|forecast|temperature)\b"
    r"(?:\s+like)?\s*"
    r"(?:(?:in|at|for)\s+(.*?))?"
    r"(?:\s+(?:today|tonight|tomorrow|now|outside|this\s+week))?"
    r"\s*$",
    re.I,
)
_WEATHER_PLACE_STOP = re.compile(
    r"\b(?:today|tonight|tomorrow|this\s+week|right\s+now|outside)\b", re.I
)
# Nearby places: "good places to visit near me", "best cafes around me".
_NEARBY_PLACES_RE = re.compile(
    r"\b(?:good|best|nice|great)\s+(?:places?|spots?|caf(?:e|es|Ã©s|Ã©|s)?|restaurants?|"
    r"parks?|malls?|things)\s+(?:to|around|near|in)\b.*\b(?:me|my\s+area|here)\b"
    r"|\bnear(?:by)?\s+me\b",
    re.I,
)
# Calendar add: "add an event to my calendar at 5pm", "set it into my calendar".
_ADD_EVENT_RE = re.compile(
    r"^(?:add|put|set|create|book)\s+(?:(?:it|this|that|the|an?\s+)?(?:event|meeting|appointment|[a-z]+)\s+)*"
    r"(?:into|to|on)\s+(?:my\s+|the\s+)?(?:calendar|schedule)\b",
    re.I,
)

# Bare local metrics: "cpu usage" alone never reaches the AI router.
_LOCAL_METRICS_RE = re.compile(
    r"^(?:(?:check|show|get|report)\s+)?"
    r"(?:my\s+|the\s+)?(?:cpu|ram|memory|disk|storage|battery)\s*"
    r"(?:usage|load|status|level|percent(?:age)?)?\s*$",
    re.I,
)

# Local file lookup: "find my file report.pdf" is NOT a web search.
# Requires an explicit file/folder/document noun: "find X on my Drive" and
# "find X's email in my contacts" are private-account lookups claimed above.
_FIND_FILE_RE = re.compile(
    r"^(?:find|search|locate|look\s+for)\s+(?:my\s+|the\s+|a\s+)?"
    r"(?:file|files|folder|directory|document|documents)\b"
    r"(?:\s+for\s+|\s+named?\s+|\s+called\s+)?(.+)$"
)

# "search youtube for lofi" / "search on youtube" / "search crex" style
# requests navigate to a known site; they are not requests for live web data.
# The actual site allowlist lives in SystemActions.WEB_APPS so "open crex" and
# "search crex" can never disagree.
_SEARCH_SITE_RE = re.compile(
    r"^(?:search|look\s+up|find)\s+(?:on\s+|in\s+)?(.+?)"
    r"(?:\s+for\s+(.+))?$"
)

# Browser qualifiers that may trail a search target: "search youtube in brave
# in a new tab". Stripped BEFORE the target is matched against WEB_APPS, so the
# browser never becomes part of the site name, and carried in the intent's
# entities so the sandbox launches that exact browser.
_SEARCH_BROWSER_RE = re.compile(
    r"\s+(?:in|on|with|using)\s+(?:the\s+)?(brave|chrome|edge|firefox|opera)"
    r"(?:\s+(?:browser|in\s+(?:a\s+)?(?:new|another)\s+tab))?\s*$",
    re.I,
)
_NEW_TAB_RE = re.compile(r"\s+(?:in\s+)?(?:a\s+)?(?:new|another|fresh)\s+tab\s*$", re.I)
# Site-specific search URL templates. Known sites without an entry open their
# home page directly; unknown non-site search targets use Google Search.
_SITE_SEARCH_URLS = {
    "youtube":       "https://www.youtube.com/results?search_query={}",
    "google":        "https://www.google.com/search?q={}",
    "spotify":       "https://open.spotify.com/search/{}",
    "amazon":        "https://www.amazon.in/s?k={}",
    "github":        "https://github.com/search?q={}",
    "reddit":        "https://www.reddit.com/search/?q={}",
    "wikipedia":     "https://en.wikipedia.org/w/index.php?search={}",
    "stackoverflow": "https://stackoverflow.com/search?q={}",
    "stack overflow":"https://stackoverflow.com/search?q={}",
    "twitter":       "https://twitter.com/search?q={}",
    "instagram":     "https://www.instagram.com/explore/search/keyword/?q={}",
    "netflix":       "https://www.netflix.com/search?q={}",
    "maps":          "https://www.google.com/maps/search/{}",
    "google maps":   "https://www.google.com/maps/search/{}",
    "gmail":         "https://mail.google.com/mail/u/0/#search/{}",
    "crex":          "https://crex.live",
    "crex live":     "https://crex.live",
}

_MEDIA_ACTION_ALIASES = {
    "pause": "pause", "resume": "resume", "stop": "pause", "skip": "next",
    "next": "next", "previous": "previous", "prev": "previous",
}

_SYSTEM_VERB_ALIASES = {
    "lock": "lock", "sleep": "sleep", "go to sleep": "sleep",
    "shutdown": "shutdown", "shut down": "shutdown", "power off": "shutdown",
    "mute": "mute", "unmute": "unmute",
    "volume up": "volume_up", "increase volume": "volume_up", "raise volume": "volume_up",
    "volume down": "volume_down", "decrease volume": "volume_down",
    "lower volume": "volume_down", "reduce volume": "volume_down",
}


# ── Code-writing requests ────────────────────────────────────────────────────
# "write a python program to swap two numbers and save it on desktop" is an
# execution request, not a chat answer that pastes a markdown block. Parse the
# language, target location and task deterministically so a degraded AI router
# can never turn it into conversation.
_CODE_VERB_RE = re.compile(
    r"^(?:write|create|generate|make|build|develop|code|draft|produce)\b", re.I
)
_CODE_NOUN_RE = re.compile(
    r"\b(?:code|program|programme|script|function|class|snippet|module|"
    r"algorithm|solution|app|application)\b",
    re.I,
)
_CODE_LANGUAGES = (
    ("python", ".py", re.compile(r"\bpython\b")),
    ("javascript", ".js", re.compile(r"\b(?:javascript|js|node(?:\.js)?)\b")),
    ("typescript", ".ts", re.compile(r"\b(?:typescript|ts)\b")),
    ("java", ".java", re.compile(r"\bjava\b")),
    ("cpp", ".cpp", re.compile(r"\b(?:c\+\+|cpp)\b")),
    ("csharp", ".cs", re.compile(r"\b(?:c#|csharp)\b")),
    ("html", ".html", re.compile(r"\bhtml\b")),
    ("css", ".css", re.compile(r"\bcss\b")),
    ("sql", ".sql", re.compile(r"\bsql\b")),
    ("bash", ".sh", re.compile(r"\b(?:bash|shell\s+script)\b")),
    ("powershell", ".ps1", re.compile(r"\bpowershell\b")),
    ("rust", ".rs", re.compile(r"\brust\b")),
    ("go", ".go", re.compile(r"\bgolang\b")),
)
_CODE_EXT_TO_LANG = {
    ".py": "python", ".js": "javascript", ".ts": "typescript", ".java": "java",
    ".cpp": "cpp", ".cc": "cpp", ".cs": "csharp", ".html": "html",
    ".css": "css", ".sql": "sql", ".sh": "bash", ".ps1": "powershell",
    ".rs": "rust", ".go": "go",
}
_CODE_EXT_PATTERN = (
    r"py|python|js|ts|java|cpp|cc|cs|html|css|sql|sh|ps1|rs|go"
)
_CODE_FILE_RE = re.compile(
    rf"([A-Za-z0-9_\-]+\.(?:{_CODE_EXT_PATTERN}))\b", re.I
)
_CODE_ABS_PATH_RE = re.compile(r'''([A-Za-z]:[\\/][^\s"'<>|?*]+)''')
_CODE_DRIVE_FOLDER_RE = re.compile(
    r"\b(?:in|to|into|on|at)\s+(?:the\s+)?([c-z])\s+(?:drive\s+)?(?:folder|drive|root)\b"
    r"|\b([c-z])\s+folder\b",
    re.I,
)
_CODE_SAVE_CLAUSE_RE = re.compile(
    r"\b(?:and\s+)?(?:save|store|put|place)\s+"
    r"(?:it|this|that|the\s+(?:code|file|script|program|programme))?\s*"
    r"(?:as|to|into|in|on|at)?\s*.*$",
    re.I,
)
_NAMED_FOLDERS = {
    "desktop": "Desktop",
    "documents": "Documents",
    "document": "Documents",
    "downloads": "Downloads",
    "download": "Downloads",
}


def _known_user_folder(folder: str) -> str:
    """Resolve a standard user folder, including OneDrive-redirected ones."""
    try:
        from core.sandbox import SecureExecutionSandbox
        return SecureExecutionSandbox._resolve_known_user_folder(
            os.environ.get("USERPROFILE", ""), folder
        )
    except Exception:
        profile = os.environ.get("USERPROFILE", "")
        return os.path.join(profile, folder) if profile else ""


def _code_slug(task: str) -> str:
    stem = _CODE_VERB_RE.sub("", task, count=1)
    stem = re.split(r"\b(?:with|using)\b", stem, maxsplit=1, flags=re.I)[0]
    stem = re.sub(
        r"\b(?:me|a|an|the|python|py|javascript|js|typescript|ts|java|c\+\+|cpp|"
        r"c#|html|css|sql|bash|powershell|rust|golang|code|program|programme|"
        r"script|function|class|snippet|module|algorithm|solution|application|app)\b",
        " ",
        stem,
        flags=re.I,
    )
    stop = {
        "to", "for", "that", "which", "of", "in", "on", "and", "or", "by",
        "from", "into", "save", "desktop", "folder", "documents", "downloads",
    }
    words = [w for w in re.findall(r"[a-z0-9]+", stem.lower()) if w not in stop][:4]
    return "_".join(words) or "script"


def _parse_write_code(text: str, low: str) -> Optional[Dict]:
    """Parse an unambiguous code-writing request into a ``write_code`` intent."""
    if not _CODE_VERB_RE.match(low):
        return None
    if not _CODE_NOUN_RE.search(low):
        return None

    raw = (text or "").strip().rstrip("?.! ")
    language, ext = "python", ".py"
    for lang_name, lang_ext, lang_re in _CODE_LANGUAGES:
        if lang_re.search(low):
            language, ext = lang_name, lang_ext
            break

    # Task text: the request without its "and save it to ..." tail.
    save_match = _CODE_SAVE_CLAUSE_RE.search(raw)
    task = raw[:save_match.start()].strip(" ,.-") if save_match else raw
    task = task.rstrip("?.! ").strip() or raw

    # 1. Explicit absolute path ("save it to C:\Users\me\Desktop\foo.py").
    abs_match = _CODE_ABS_PATH_RE.search(raw)
    explicit_file = None
    abs_path = None
    if abs_match:
        abs_path = abs_match.group(1).rstrip(".,;:")
        if os.path.splitext(abs_path)[1]:
            explicit_file = abs_path
            abs_path = None

    # 2. Explicit filename anywhere ("save it as swap.py").
    if explicit_file is None:
        file_match = _CODE_FILE_RE.search(raw)
        if file_match:
            explicit_file = file_match.group(1)
            if language == "python" and os.path.splitext(explicit_file)[1].lower() in _CODE_EXT_TO_LANG:
                language = _CODE_EXT_TO_LANG[os.path.splitext(explicit_file)[1].lower()]

    # 3. Directory target: explicit absolute directory or "<X> folder".
    target_dir = abs_path
    if target_dir is None:
        drive_match = _CODE_DRIVE_FOLDER_RE.search(raw)
        if drive_match:
            drive = (drive_match.group(1) or drive_match.group(2) or "").upper()
            if drive:
                target_dir = f"{drive}:\\"
    if target_dir is None:
        for word, folder_name in _NAMED_FOLDERS.items():
            if re.search(rf"\b{word}\b", low):
                target_dir = _known_user_folder(folder_name)
                break

    if explicit_file is None:
        explicit_file = f"{_code_slug(task)}{ext}"
    elif not os.path.splitext(explicit_file)[1]:
        explicit_file = f"{explicit_file}{ext}"

    # No location stated: default to the user's Desktop rather than replying
    # with a copy-paste snippet.
    if target_dir is None:
        target_dir = _known_user_folder("Desktop")

    file_path = (
        explicit_file
        if os.path.isabs(explicit_file)
        else os.path.join(target_dir, explicit_file)
    )

    entities: Dict[str, str] = {"file_path": file_path, "task": task, "language": language}
    # If the user pasted literal code, pass it through untouched.
    if re.search(r"\b(?:save|store|put)\s+(?:this|the\s+following)\s+code\s*:", raw, re.I):
        code_match = re.search(r":\s*(.+)$", raw, re.S)
        if code_match and code_match.group(1).strip():
            entities["code"] = code_match.group(1).strip()
    return {"type": "command", "intent": "write_code", "entities": entities, "confidence": 88}


def normalize_request(text: str) -> str:
    """Lowercase, strip trailing punctuation and politeness ("can you ...")."""
    low = (text or "").strip().lower().rstrip("?.!")
    return _POLITE_PREFIX.sub("", low).strip()


def _looks_like_command(low: str) -> bool:
    if not low:
        return False
    starts_verb = any(low == v or low.startswith(v + " ") for v in _IMPERATIVE_VERBS)
    if not starts_verb:
        return False
    # "what is open ..." style questions stay conversation.
    if any(low.startswith(opener) for opener in _CHAT_OPENERS):
        return False
    return True


def classify_command(text: str) -> Optional[Dict]:
    """Return a router-shaped dict for an unambiguous command, else None.

    Shape matches IntentRouter.route() output:
        {"type": "command", "intent": ..., "entities": {...}, "confidence": n}
    """
    low = normalize_request(text)

    # Bare local metrics ("cpu usage") carry no verb, so the imperative gate
    # below would skip them: claim them explicitly before that gate.
    if _LOCAL_METRICS_RE.match(low):
        from cognition.capability_registry import extract_metrics_from_text
        _metrics = extract_metrics_from_text(low)
        if _metrics:
            return {"type": "command", "intent": "get_system_info",
                    "entities": {"info_type": ", ".join(_metrics)}, "confidence": 82}

    # Weather questions ("what's the weather today") are commands even though
    # they start with a question word: claim them before the imperative gate.
    m = _WEATHER_RE.match(low)
    if m:
        place = (m.group(1) or "").strip(" ,.")
        place = re.sub(r"^(?:in|at|for)\s+", "", place, flags=re.I)
        place = _WEATHER_PLACE_STOP.sub("", place).strip(" ,.")
        return {"type": "command", "intent": "get_weather",
                "entities": {"location": place}, "confidence": 85}

    # Nearby places ("best cafes near me") have no imperative verb: claim
    # them before the gate too, as a Google Maps search.
    if _NEARBY_PLACES_RE.search(low):
        from urllib.parse import quote_plus

        return {"type": "command", "intent": "open_url",
                "entities": {"url": "https://www.google.com/maps/search/"
                                     + quote_plus("good places near me")},
                "confidence": 85}

    # Code-writing requests are execution, never a chat markdown reply.
    _wc = _parse_write_code(text, low)
    if _wc:
        return _wc

    if not _looks_like_command(low):
        return None

    # ── Calendar add ───────────────────────────────────────────────────────
    m = _ADD_EVENT_RE.match(low)
    if m:
        from utilities.nl_datetime import strip_when

        title = strip_when(low)
        # Drop the leading verb and the "to/on my calendar" tail, leaving the
        # event title itself ("add a dentist appointment to my calendar").
        title = re.sub(r"^(?:add|put|set|create|book)\s+(?:a\s+|an\s+)?", "", title).strip(" ,.-")
        title = re.sub(r"\s*(?:into|to|on)\s+(?:my\s+|the\s+)?(?:calendar|schedule)\b.*$", "", title).strip(" ,.-")
        title = re.sub(r"^(?:it\s+)?(?:this|that|the)?\s*", "", title).strip(" ,.-")
        return {"type": "command", "intent": "add_event",
                "entities": {"summary": title or "Event", "when": low}, "confidence": 82}

    # ── Media playback ─────────────────────────────────────────────────────
    m = _MEDIA_RE.match(low)
    if m:
        action = _MEDIA_ACTION_ALIASES.get(m.group(1), m.group(1))
        return {"type": "command", "intent": "media_control",
                "entities": {"action": action}, "confidence": 85}

    m = _PLAY_RE.match(low)
    if m and m.group(1).strip() not in ("it", "that", "this", "music", "song"):
        return {"type": "command", "intent": "play_song",
                "entities": {"song": m.group(1).strip()}, "confidence": 80}

    # ── OS state (volume, mute, lock, sleep, shutdown) ──────────────────────
    m = _LOCK_RE.match(low)
    if m:
        phrase = m.group(1)
        action = _SYSTEM_VERB_ALIASES.get(phrase, "lock")
        return {"type": "command", "intent": "system_action",
                "entities": {"action": action}, "confidence": 85}

    # Natural volume phrasings first ("decrease the volume", "turn it up").
    # DOWN before UP: "turn it down" must never be read as volume_up.
    if _VOL_DOWN_RE.match(low):
        return {"type": "command", "intent": "system_action",
                "entities": {"action": "volume_down"}, "confidence": 85}
    if _VOL_UP_RE.match(low):
        return {"type": "command", "intent": "system_action",
                "entities": {"action": "volume_up"}, "confidence": 85}
    m = _VOL_SET_RE.match(low)
    if m:
        level = max(0, min(100, int(m.group(1))))
        return {"type": "command", "intent": "system_action",
                "entities": {"action": "set_volume", "level": level}, "confidence": 82}

    m = _VOLUME_RE.match(low)
    if m:
        phrase = m.group(1)
        action = _SYSTEM_VERB_ALIASES.get(phrase)
        if action is None:
            if phrase.startswith("set volume"):
                pct = re.search(r"(\d+)", low)
                if pct:
                    return {"type": "command", "intent": "system_action",
                            "entities": {"action": "set_volume", "level": int(pct.group(1))},
                            "confidence": 80}
            action = "mute"
        return {"type": "command", "intent": "system_action",
                "entities": {"action": action}, "confidence": 80}

    # ── Screenshot / translate ─────────────────────────────────────────────
    if _SCREENSHOT_RE.match(low):
        return {"type": "command", "intent": "screenshot", "entities": {},
                "confidence": 85}

    m = _TRANSLATE_RE.match(low)
    if m:
        return {"type": "command", "intent": "translate",
                "entities": {"text": m.group(1).strip(), "target_language": m.group(2).strip()},
                "confidence": 80}

    # ── Private connected-account lookups ─────────────────────────────────
    # These claim the request BEFORE generic search/file branches: a private
    # lookup must never be answered with public web search.
    m = _CONTACTS_RE.match(low)
    if m:
        q = ""
        mm = _CONTACTS_NAME_RE.match(low)
        if mm:
            q = mm.group(1).strip()
            # Possessive "'s" / "s" is the person marker, not part of the name.
            q = re.sub(r"(?:'s|(?<=[a-z])s)$", "", q).strip()
        else:
            # "find contact priya" / "search contacts for raj": strip the
            # leading contact noun so the name itself becomes the query.
            q = re.sub(r"^(?:find|search|look\s*up|look\s+up|check|get|show)\s+"
                       r"(?:my\s+|the\s+)?(?:google\s+)?(?:contacts?|address\s*book)"
                       r"(?:\s+(?:for|named?|called)\s+)?", "", low).strip()
        # "check my contacts" alone has no query: let the capability ask.
        return {"type": "command", "intent": "search_contacts",
                "entities": {"query": q}, "confidence": 85}

    m = _DRIVE_RE.match(low)
    if m:
        q = (m.group(1) or m.group(2) or "").strip()
        return {"type": "command", "intent": "find_drive_file",
                "entities": {"query": q}, "confidence": 85}

    # ── Local system diagnostics ───────────────────────────────────────────
    if _LOCAL_HEALTH_RE.search(low):
        return {"type": "command", "intent": "system_health",
                "entities": {}, "confidence": 82}

    # ── Local system metrics ───────────────────────────────────────────────
    from cognition.capability_registry import extract_metrics_from_text
    _metrics = extract_metrics_from_text(low)
    if _metrics and ("cpu" in low or "ram" in low or "memory" in low
                     or "disk" in low or "storage" in low or "battery" in low):
        # A trailing metric mention inside a multi-step request ("open brave
        # and check battery") must not claim the whole sentence as one
        # system_info command; the planner splits and runs both operations.
        if re.match(r"^(?:open|launch|start|close|play|send|type|take|translate)\b", low) \
                and re.search(r"\b(?:and|then)\b", low):
            return None
        return {"type": "command", "intent": "get_system_info",
                "entities": {"info_type": ", ".join(_metrics)}, "confidence": 82}

    # ── Browser search workflow ────────────────────────────────────────────
    # "open Google and search for FastAPI tutorials" is a browser request,
    # never a local app or file named after the whole phrase.
    m = _WEB_SEARCH_RE.match(low)
    if m:
        query = m.group(2).strip().rstrip("?.!")
        if query:
            from urllib.parse import quote_plus
            return {"type": "command", "intent": "open_url",
                    "entities": {
                        "url": f"https://www.google.com/search?q={quote_plus(query)}",
                        "browser": m.group(1),
                    }, "confidence": 85}

    # ── Messaging ──────────────────────────────────────────────────────────
    # "close whatsapp" / "open whatsapp" are app-management commands, not
    # sends: the bare keyword must never claim them before the close/open
    # branches below.
    if _WHATSAPP_RE.search(low) and not re.match(r"^(?:open|launch|start|close|quit|exit)\b", low):
        return {"type": "command", "intent": "send_message",
                "entities": {}, "confidence": 70}

    # ── Google Workspace ───────────────────────────────────────────────────
    # "find raj's email in my contacts" is already claimed above; the generic
    # email pattern must not steal it or any other private-lookup phrasing.
    if _CONTACTS_RE.match(low) is None and _CONTACTS_NAME_RE.match(low) is None:
        for pattern, intent in _GOOGLE_PATTERNS:
            if pattern.search(low):
                if intent == "read_email":
                    if re.search(r"\b(draft|compose|write|prepare)\b", low):
                        return {"type": "command", "intent": "draft_email",
                                "entities": {}, "confidence": 75}
                    if re.search(r"\b(send|reply)\b", low):
                        return {"type": "command", "intent": "send_message",
                                "entities": {}, "confidence": 70}
                    if re.search(r"\b(read|check|show|list|open|any)\b", low):
                        return {"type": "command", "intent": "read_email",
                                "entities": {}, "confidence": 75}
                if intent == "schedule_event":
                    # "add ... to my calendar" is add_event, not schedule_event.
                    if _ADD_EVENT_RE.match(low):
                        pass  # fall through to the add_event branch below
                    else:
                        return {"type": "command", "intent": "schedule_event",
                                "entities": {"summary": text}, "confidence": 72}
                if intent == "add_task" and re.search(r"\b(add|create|set|remind)\b", low):
                    return {"type": "command", "intent": "add_task",
                            "entities": {"title": text}, "confidence": 72}

    # ── Browser tabs ──────────────────────────────────────────────────────
    if _TAB_RE.match(low):
        from cognition.command_parser import CommandParser
        _close_requested = low.startswith("close")
        _tab_text = re.sub(r"^(?:open|close|switch to|go to|show)\s+", "", low).strip()
        action, count = CommandParser.parse_tab(_tab_text)
        if _close_requested:
            action, count = "close", 1
        if action is None:
            # "next tab" / "previous tab" without a leading verb.
            action = {"next": "next", "previous": "prev", "prev": "prev"}.get(low.split()[0])
            count = 1
        if action:
            return {"type": "command", "intent": "browser_tab",
                    "entities": {"action": action, "count": count}, "confidence": 85}

    # ── Window management ─────────────────────────────────────────────────
    m = _WINDOW_RE.match(low)
    if m:
        verb = m.group(1)
        if verb.startswith("minimi"):
            action = "minimize"
        elif verb.startswith("maximi"):
            action = "maximize"
        elif verb == "restore":
            action = "restore"
        else:
            action = "show_desktop" if "desktop" in low else "restore"
        entities = {"action": action}
        # "minimize ALL windows" means every window, not just the focused one.
        if re.search(r"\ball\b", low):
            entities["target"] = "*"
        return {"type": "command", "intent": "window_manage",
                "entities": entities, "confidence": 85}

    # "minimize brave" / "maximize chrome" act on a named window.
    m = _WINDOW_TARGET_RE.match(low)
    if m:
        _verb, _target = m.group(1), m.group(2).strip()
        # "minimize the window" etc. are covered above; skip generic words.
        if _target not in ("window", "windows", "app", "the app", "it", "this"):
            _action = ("minimize" if _verb.startswith("minimi")
                       else "maximize" if _verb.startswith("maximi") else "restore")
            return {"type": "command", "intent": "window_manage",
                    "entities": {"action": _action, "target": _target},
                    "confidence": 82}

    # ── Keyboard input ────────────────────────────────────────────────────
    m = _KEYS_RE.match(low)
    if m:
        return {"type": "command", "intent": "type_text",
                "entities": {"text": m.group(2).strip()}, "confidence": 80}
    m = _SEQ_KEYS_RE.match(low)
    if m:
        return {"type": "command", "intent": "press_key",
                "entities": {"key": m.group(1)}, "confidence": 80}
    m = _SCROLL_RE.match(low)
    if m:
        return {"type": "command", "intent": "scroll",
                "entities": {"direction": m.group(1)}, "confidence": 80}

    # ── Local file lookup ────────────────────────────────────────────────
    # Must run BEFORE the site-search branch, which would otherwise turn
    # "find my file report.pdf" into a Google search.
    m = _FIND_FILE_RE.match(low)
    if m:
        return {"type": "command", "intent": "find_file",
                "entities": {"query": m.group(1).strip()}, "confidence": 80}

    # ── Window / app management ───────────────────────────────────────────
    m = _OPEN_RE.match(low)
    if m:
        app = m.group(2).strip()
        # "open app brave" / "open the application called brave" carries a
        # target-type qualifier, not part of the program name. "app store" is
        # a real name and stays untouched.
        if not re.match(r"^(?:the\s+)?app\s+store\b", app, re.I):
            app = re.sub(
                r"^(?:the\s+)?(?:app|application)\s+(?:(?:called|named)\s+)?",
                "",
                app,
                flags=re.I,
            ).strip() or app
        # "open brave and check battery" / "open brave,calculator,maps" is a
        # multi-step request, never an app named after the whole remainder.
        # Decline here so the planner (or AI router) can split it instead of
        # failing to launch the joined text.
        if re.search(
            r"[,;?]|\b(?:and\s+then|and\s+also|after\s+that|then|meanwhile|"
            r"also|plus|and)\b",
            app,
            re.I,
        ):
            return None
        # "open youtube in brave" names a browser, not an app called
        # "youtube in brave": carry it separately for the sandbox to honour.
        entities = {"app": app}
        bm = _SEARCH_BROWSER_RE.search(app)
        if bm:
            entities["app"] = app[:bm.start()].strip()
            entities["browser"] = bm.group(1).lower()
        return {"type": "command", "intent": "open_app",
                "entities": entities, "confidence": 75}

    # ── Site search: "search youtube [for X]" navigates, never live data ───
    m = _SEARCH_SITE_RE.match(low)
    if m:
        target = m.group(1).strip()
        query = (m.group(2) or "").strip()
        # "search for fastapi tutorials": the regex stops at the first token,
        # so "for" lands in target with no query. It is a search phrase, not a
        # site name — move the rest into the query.
        if not query and re.match(r"^for\s+", target, re.I):
            target = re.sub(r"^for\s+", "", target, count=1, flags=re.I).strip()

        # Pull an explicit browser out of the target ("youtube in brave") so it
        # is honoured instead of being glued to the site name, and drop a
        # trailing "in a new tab" (a tab is how every URL opens anyway).
        browser = ""
        while True:
            bm = _SEARCH_BROWSER_RE.search(target)
            if not bm:
                break
            browser = bm.group(1).lower()
            target = target[:bm.start()].strip()
        target = _NEW_TAB_RE.sub("", target).strip()
        # The same qualifier can trail the query: "search youtube for lofi in brave".
        if query and not browser:
            qm = _SEARCH_BROWSER_RE.search(query)
            if qm:
                browser = qm.group(1).lower()
                query = query[:qm.start()].strip()
        if query:
            query = _NEW_TAB_RE.sub("", query).strip()

        from execution.system_actions import SystemActions
        # Known web apps are canonical and cover crex/youtube/google/etc.
        if target in SystemActions.WEB_APPS:
            home_url = SystemActions.WEB_APPS[target]
            template = _SITE_SEARCH_URLS.get(target, home_url)
        elif SystemActions.is_url(target):
            home_url = SystemActions.normalize_url(target)
            template = _SITE_SEARCH_URLS.get("google", "https://www.google.com/search?q={}")
        else:
            # Unknown target: "search python tutorials" is a Google search for
            # the whole phrase; "search crex" is caught above through WEB_APPS.
            home_url = "https://www.google.com"
            template = "https://www.google.com/search?q={}"
            query = f"{target} {query}".strip() if query else target
        if query:
            from urllib.parse import quote_plus
            url = template.format(quote_plus(query))
        else:
            url = home_url
        entities = {"url": url}
        if browser:
            entities["browser"] = browser
        return {"type": "command", "intent": "open_url",
                "entities": entities, "confidence": 82}

    m = _CLOSE_RE.match(low)
    if m:
        return {"type": "command", "intent": "close_app",
                "entities": {"app": m.group(1).strip()}, "confidence": 75}

    m = _FOCUS_RE.match(low)
    if m:
        app = m.group(2).strip()
        # "switch to brave and resume" is a multi-step request, not an app
        # named "brave and resume". Decline so the planner can split it.
        if re.search(
            r"[,;?]|\b(?:and\s+then|and\s+also|after\s+that|then|meanwhile|"
            r"also|plus|and)\b",
            app,
            re.I,
        ):
            return None
        return {"type": "command", "intent": "focus_app",
                "entities": {"app": app}, "confidence": 75}

    return None


# Intents the execution layer (sandbox + ActionExecutor) can actually perform.
# AI output with any other intent must not be trusted over the classifier.
EXECUTABLE_INTENTS = frozenset({
    "open_app", "open_url", "play_song", "media_control", "system_action",
    "screenshot", "translate", "send_message", "get_system_info", "get_weather",
    "close_app", "focus_app", "analyze_data",
    "browser_tab", "window_manage", "type_text", "press_key", "scroll",
    "find_file",
    "read_email", "draft_email", "schedule_event", "add_task",
    "write_code",
    # Capabilities the universal registry executes (cognition/capability_registry.py).
    "list_tasks", "list_calendar", "search_contacts", "find_drive_file",
    "youtube_channel", "system_health", "list_scheduled", "add_event",
    "answer_question",
})


def is_actionable(ai_data: Optional[Dict]) -> bool:
    """True when the AI output already routes to execution (command/query)."""
    if not ai_data:
        return False
    return ai_data.get("type") in ("command", "query")


def is_executable(ai_data: Optional[Dict]) -> bool:
    """True when the AI intent is one the execution layer implements."""
    if not ai_data:
        return False
    return ai_data.get("intent") in EXECUTABLE_INTENTS
