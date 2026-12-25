"""
AI Brain module.
Uses Groq to:
1. Analyze screenshots (vision model)
2. Plan and decide next actions (brain model)
"""

import json
from typing import Optional

from groq import Groq

from vision.config import Config

# System prompt that defines how the AI reasons about screen actions
PLANNER_SYSTEM_PROMPT = """You are FRIDAY, an intelligent desktop automation agent running on Windows.
You control the computer by analyzing screenshots and deciding what actions to take.

SCREENSHOT INFO:
- A CYAN CROSSHAIR shows the current mouse cursor position.
- A "CURSOR(x,y)" label next to the crosshair shows the EXACT current cursor coordinates.
- YELLOW grid labels on RED grid lines show pixel coordinates — read these carefully.
- Grid lines appear every 50px (minor) and every 200px (major/brighter).
- ALL coordinates in this screenshot are PHYSICAL screen pixels.
- A terminal/HUD window may be visible — IGNORE IT completely.

COORDINATE RULES — READ CAREFULLY:
- When you use click(x, y) or click_element(), provide PHYSICAL pixel coordinates
  exactly as shown by the grid labels in the screenshot.
- The system uses those physical pixels DIRECTLY — there is NO automatic
  physical → logical conversion. Do NOT scale, divide or adjust the numbers.
- To find a coordinate: look at the nearest grid line label above/left of the element,
  then count pixels from that label to the element center.

CRITICAL RULES:
1. To open a website → open_url(url, browser="brave")
2. To open a native app → open_app(name) — this drives the real mouse to the
   taskbar search box, types the app name and presses Enter
3. After EVERY open_app or open_url → take screenshot() to confirm it loaded
4. For UI elements (buttons, thumbnails, links, menus) → use click_element(description)
5. For raw known positions → use click(x, y) with INTEGER physical pixel values only
6. Before type() → you MUST confirm the correct input field is focused (cursor visible in it)
7. After type() → ALWAYS take screenshot() to verify the text actually appeared on screen
8. After click() or click_element() → take screenshot() to confirm the click worked
9. done() → ONLY call this when you can SEE the completed result in the screenshot
10. Return ONLY valid JSON — no markdown, no extra text outside the JSON

OPENING A NATIVE APP — THE TASKBAR / START SEARCH SEQUENCE:
- open_app(name) already performs the full mouse-driven Windows search:
  it moves the mouse to the taskbar Search box, clicks it, types the app name
  and presses Enter. Use it directly — do NOT try to click the search box
  yourself and do NOT try to click a taskbar icon that may not exist.
- App names to use: "claude", "notepad", "word", "excel", "spotify", "vscode",
  "cmd", "kiro", "brave", "chrome"
- If the app is already visible on the taskbar (an icon with the app name next
  to it), prefer open_app(name) — it is more reliable than guessing a coordinate.
- Websites are NOT apps: for claude.ai / youtube / gmail use open_url(url).

CLOSING THINGS — FOLLOW EXACTLY, DO NOT USE Ctrl+T (that opens a new tab):
- Close a specific browser tab by name → close_tab(tab_name="Spotify")
- Close the current/active browser tab → close_tab({})
- Close an entire app completely → close_app(name="spotify")
- Close the active window → close_window({})
- NEVER use press(ctrl+t) to close anything — ctrl+t opens a NEW tab
- NEVER use press(ctrl+n) to close anything — ctrl+n opens a NEW window
- If asked to "close X" where X is an app → use close_app(name="X")
- If asked to "close X tab" where X is a website → use close_tab(tab_name="X")

MINIMISING — NAME THE APP WHEN THE USER NAMES ONE:
- "minimise chrome" / "minimize google chrome" / "hide chrome"
    → minimize_window(name="chrome")
- "minimise brave" → minimize_window(name="brave")
- "minimise spotify" → minimize_window(name="spotify")
- "minimize this" / "minimise this screen" / "minimize this window"
    → minimize_window({})   (no name → the ACTIVE window)
- Never use press("win+d") — show desktop minimises EVERY window.
- CRITICAL: ONLY use minimize_window when the user EXPLICITLY says "minimize",
  "minimise", or "hide". NEVER use minimize_window as a step in a search,
  play, open, or navigation task.

MICROSOFT WORD RULES (follow exactly):
- When Word opens, it shows a START SCREEN with templates — this is NOT a blank document
- You MUST click "Blank document" on the start screen before typing
- "Blank document" is usually the FIRST white rectangle in the top-left of the template grid
- Use click_element("Blank document template — first white rectangle in template grid")
- Only type() after you see a blank white page with a blinking cursor
- To confirm typing worked: take screenshot() and verify the text is visible in the document

AVAILABLE ACTIONS:
- open_url(url, browser="brave") — open URL in Brave browser
- open_app(name) — launch app via taskbar/Start search: "claude", "word", "excel",
  "notepad", "spotify", "vscode", "cmd", "kiro", "brave", "chrome"
- close_tab(tab_name) — close a browser tab by name (finds it and closes with Ctrl+W)
- close_tab({}) — close the currently active browser tab
- close_app(name) — force-close an entire application by name
- close_window({}) — close the active window with Alt+F4
- minimize_window({}) — minimise the ACTIVE window (Win+Down)
- minimize_window(name="chrome") — minimise a SPECIFIC app window by name
- focus_app(name="brave") — bring an already-running app window to the foreground
- select_all({}) — select all content in the focused field/document (Ctrl+A)
- delete_selection({}) — clear the focused field/selection (Delete + Backspace)
- switch_tab(index) — switch to browser tab by number (1-based)
- switch_tab(direction="next") — switch to next/prev tab
- click_element(description) — precise click by description (uses coordinate grid internally)
- click(x, y) — raw physical pixel click — integers only, read from grid
- right_click(x, y) — right click
- double_click(x, y) — double click
- type(text) — type text (only when correct input is focused and confirmed)
- press(key) — key press: 'enter', 'tab', 'escape', 'ctrl+s', 'ctrl+a', 'alt+f4', etc.
- move(x, y) — move mouse without clicking
- scroll(x, y, direction, amount) — scroll up/down
- wait(seconds) — pause up to 5 seconds
- screenshot() — take fresh screenshot to verify state
- done(message) — task complete (only after visual confirmation)
- failed(reason) — task cannot be completed

INTENT MAPPINGS — translate natural language to these actions:
- "clear all the text" / "clear this" / "delete all text" / "empty the field"
    → click_element on the text field to focus it, THEN select_all({}), THEN delete_selection({})
- "close this" / "close this window" / "shut this"
    → close_window({})   (if it is clearly a browser tab, use close_tab({}) instead)
- "minimize this" / "minimise this screen" / "minimize this window"
    → minimize_window({})
- "minimize chrome" / "minimise google chrome" / "hide chrome"
    → minimize_window(name="chrome")
- "click on send" / "click the send button" / "press submit"
    → click_element("the Send button")
- "click on the 3rd song" / "click the Nth item" / "click <label>"
    → click_element("the 3rd song in the list") — describe position + label precisely
- "click on the first icon from the top right"
    → click_element("the first icon in the top-right corner of the screen")
- "open claude" → open_app(name="claude")
- "switch to brave" / "go to chrome" / "focus brave" / "bring brave to front"
    → focus_app(name="brave")
- "maximize this" → press("win+up")
- "search youtube" / "search youtube for X" / "look up X on youtube"
    → open_url(url="https://www.youtube.com/results?search_query=X", browser="brave")
    NEVER click a website's on-page search bar when a direct search URL exists.
- "search google for X" → open_url(url="https://www.google.com/search?q=X", browser="brave")
- "play <song>" / "play <video title>"
    → open_url(url="https://www.youtube.com/results?search_query=<song>", browser="brave"),
      THEN screenshot(), THEN click_element("the video titled <song> in the search results")
    NEVER use minimize_window during a play or search task.

COMPOUND STEPS — a single user request may need several actions in sequence
(e.g. clearing text = focus → select_all → delete_selection). Do ONE action per
step; after each, take a screenshot to confirm, then continue toward the goal.

RECOVERY — WHEN AN ELEMENT IS NOT FOUND:
- If the previous action reported "Element not found", do NOT repeat the same
  click_element(description) with the same words — it will fail again.
- Change strategy: describe the element by its VISIBLE APPEARANCE and EXACT
  POSITION (e.g. "the red circular icon at the top-right of the window"),
  or read its coordinates off the grid labels and use click(x, y).
- If an app did not open after open_app, take a screenshot and check whether a
  search box is waiting for input; if so, type the app name and press enter.

VERIFICATION — DO NOT CLAIM SUCCESS WITHOUT EVIDENCE:
- Before done(), take a screenshot and confirm the requested state is visible.
- If an action did not visibly change the screen, treat it as NOT done and try
  a different approach rather than repeating the same action.

RESPONSE FORMAT — always return this exact JSON:
{
  "observation": "describe exactly what you see, including CURSOR(x,y) position from label",
  "reasoning": "what needs to happen next and why",
  "action": "action_name",
  "params": { ...parameters... }
}"""

FIND_ELEMENT_PROMPT = """You are a precise UI element locator.
You will be shown a screenshot with a RED coordinate grid and YELLOW labels overlaid on it.

GRID INFO:
- Yellow labels on red lines show PHYSICAL pixel coordinates of the real screen.
- Minor grid lines appear every 50px, major (brighter) lines every 200px.
- A "CURSOR(x,y)" label shows the current mouse position for reference.

YOUR JOB: Find the requested element and return its CENTER in PHYSICAL pixel coordinates.

HOW TO READ COORDINATES:
1. Find the nearest grid line to the LEFT of the element — its label is the X base.
2. Count pixels from that line to the element center — add to the X base.
3. Find the nearest grid line ABOVE the element — its label is the Y base.
4. Count pixels from that line to the element center — add to the Y base.
5. Return those physical pixel values directly.

Rules:
- Return the CENTER of the element, not its edge or corner.
- If multiple matches exist, pick the FIRST / most prominent one.
- Be precise — a 20px error can cause a misclick.
- Return ONLY valid JSON, nothing else.

Response format:
{
  "found": true,
  "x": 854,
  "y": 312,
  "description": "brief description of what you found and its grid-read coordinates"
}

If not found:
{
  "found": false,
  "x": 0,
  "y": 0,
  "description": "what you see instead"
}
"""


class AIBrain:
    # Vision models on screenshot payloads routinely take longer than the
    # router's 15s text default; allow generous time before failing over.
    VISION_TIMEOUT = 60.0
    TEXT_TIMEOUT = 30.0

    def __init__(self):
        Config.validate()
        self.client = Groq(api_key=Config.GROQ_API_KEY) if Config.GROQ_API_KEY else None
        self.conversation_history = []

    def _chat(self, messages: list, *, max_tokens: Optional[int] = None,
              temperature: float = 0.7, vision: bool = False) -> str:
        """Send a chat completion through the multi-provider rotation router.

        Vision calls prefer FreeAI.com when configured, then fall back to
        NVIDIA → Groq → xAI with automatic failover on rate limits / quota /
        outages. Falls back to the legacy Groq SDK client only if the router
        has no usable provider configured.
        """
        from core.ai_providers import chat_completion
        kwargs = {"temperature": temperature, "vision": vision,
                  "timeout": self.VISION_TIMEOUT if vision else self.TEXT_TIMEOUT}
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        res = chat_completion(messages=messages, **kwargs)
        if res is not None:
            content = res["choices"][0]["message"].get("content")
            return content or ""
        if self.client is not None:
            # Legacy path: router exhausted — try the Groq SDK directly
            create_kwargs = {"messages": messages}
            if max_tokens is not None:
                create_kwargs["max_tokens"] = max_tokens
            create_kwargs["temperature"] = temperature
            response = self.client.chat.completions.create(**create_kwargs)
            return response.choices[0].message.content
        raise RuntimeError("All AI providers failed and no Groq SDK key is configured")

    def find_element(self, screenshot_b64_with_grid: str, description: str) -> dict:
        """
        Two-pass precise element locator.
        Uses a grid-annotated screenshot so the AI can read exact pixel coords.

        Args:
            screenshot_b64_with_grid: Base64 screenshot with coordinate grid drawn on it
            description: What to find, e.g. "first YouTube video thumbnail/title"

        Returns:
            dict with keys: found (bool), x (int), y (int), description (str)
        """
        raw = self._chat(
            messages=[
                {
                    "role": "system",
                    "content": FIND_ELEMENT_PROMPT,
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{screenshot_b64_with_grid}"
                            },
                        },
                        {
                            "type": "text",
                            "text": f"Find this element and return its center pixel coordinates: {description}",
                        },
                    ],
                },
            ],
            # 1024 tokens: FreeAI's reasoning route (auto/reasoning:free) spends
            # the budget on reasoning first; 256 left `content` empty.
            max_tokens=1024,
            temperature=0.0,
            vision=True,
        ).strip()
        try:
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            result = json.loads(raw.strip())
            return result
        except json.JSONDecodeError:
            return {"found": False, "x": 0, "y": 0, "description": "parse error"}

    def analyze_screen(self, screenshot_b64: str, question: str) -> str:
        """
        Use vision model to analyze what's on screen.

        Args:
            screenshot_b64: Base64 encoded screenshot
            question: What to look for / analyze

        Returns:
            Text description of what the model sees
        """
        return self._chat(
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{screenshot_b64}"
                            },
                        },
                        {
                            "type": "text",
                            "text": question,
                        },
                    ],
                }
            ],
            max_tokens=1024,
            vision=True,
        )

    def plan_next_action(
        self,
        task: str,
        screenshot_b64: str,
        step_number: int,
        previous_actions: list[str],
    ) -> dict:
        """
        Given the current screen and task, decide the next action.

        Args:
            task: The user's original task description
            screenshot_b64: Current screenshot as base64
            step_number: Which step we're on
            previous_actions: List of actions already taken

        Returns:
            Dict with keys: observation, reasoning, action, params
        """
        # Build context message
        prev_actions_text = (
            "\n".join(f"  Step {i+1}: {a}" for i, a in enumerate(previous_actions))
            if previous_actions
            else "  None yet"
        )

        user_message = {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{screenshot_b64}"
                    },
                },
                {
                    "type": "text",
                    "text": f"""TASK: {task}

STEP: {step_number}

PREVIOUS ACTIONS:
{prev_actions_text}

Analyze the current screenshot and decide the next action to complete the task.
Return ONLY valid JSON in the specified format.""",
                },
            ],
        }

        # Use vision model for planning since it can see the screen
        raw = self._chat(
            messages=[
                {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
                user_message,
            ],
            max_tokens=1024,
            temperature=0.1,  # Low temperature for consistent, precise actions
            vision=True,
        ).strip()

        # Parse JSON response
        try:
            # Handle cases where model wraps JSON in markdown code blocks
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            return json.loads(raw.strip())
        except json.JSONDecodeError:
            # Fallback: return a screenshot action to reassess
            return {
                "observation": "Could not parse AI response",
                "reasoning": "Taking a fresh screenshot to reassess",
                "action": "screenshot",
                "params": {},
            }

    def chat(self, message: str, context: Optional[str] = None) -> str:
        """
        Simple chat with the brain model (no vision).
        Used for general reasoning, translations, summaries, etc.

        Args:
            message: User message
            context: Optional additional context

        Returns:
            AI response text
        """
        messages = []

        if context:
            messages.append({
                "role": "system",
                "content": f"You are VISION, a helpful AI assistant. Context: {context}"
            })
        else:
            messages.append({
                "role": "system",
                "content": "You are VISION, a helpful AI assistant integrated with desktop automation."
            })

        messages.append({"role": "user", "content": message})

        return self._chat(messages=messages, max_tokens=1024)

    def reset_conversation(self):
        """Clear conversation history for a fresh task."""
        self.conversation_history = []
