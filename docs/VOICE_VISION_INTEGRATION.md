# Voice + Vision Integration

J.A.R.V.I.S. combines spoken language with real-time visual understanding, allowing you to interact with your desktop naturally using multimodal references. The Vision system is activated with the **"vision"** prefix.

---

## Wake Word

Say or type `vision <task>` to route any command to the Vision agent:

```
vision click the submit button
vision what's on screen
vision read this error message
vision open chrome and go to github
```

---

## 🏗️ Architecture

The integration is managed by the **MultimodalResolver** (`core/multimodal.py`), which bridges the gap between the **Voice Agent** and the **Vision Agent**.

### 1. Visual Reference Resolution
The system grounds spoken references like "this", "that", "here", or "the popup" to physical UI elements or coordinates using:
- **Cursor Saliency**: Resolves "this" or "here" by identifying the UI element currently under your mouse.
- **Accessibility Tree**: Maps semantic names (e.g., "click the send button") to structured UI controls.
- **AI Vision Fallback**: Uses the **AIBrain** and a coordinate grid to find elements that lack accessibility data (e.g., custom web buttons or popups).

### 2. Interaction Planning
Once a reference is grounded, the **VisualInteractionPlanner** converts it into a concrete action (click, double-click, etc.) with precise coordinates, which is then executed by the **Action Agent**.

---

## 🗣️ Supported Commands

### Cursor-Based Interactions
- **"Click this"**: Clicks the element your mouse is currently hovering over.
- **"Read here"**: OCRs the text at your current cursor position.
- **"Scroll this"**: Identifies the scrollable container under the cursor and performs a contextual scroll.

### Semantic Grounding
- **"Click the blue button"**: Searches the screen for a button matching the description.
- **"Close that popup"**: Detects and dismisses the most likely popup window.
- **"Open the first result"**: Identifies and clicks the first item in a list or search result.

### Contextual References
- **"Reply to him"**: (In a chat app) Detects the active conversation and focuses the input field.
- **"What am I looking at?"**: Summarizes the visible content of the active window.

---

## 🛡️ Safety & Confidence

To ensure reliable automation:
- **Multimodal Confidence Engine**: Every resolution generates a confidence score.
    - **High (>0.9)**: Automatic execution.
    - **Medium (0.7-0.9)**: Soft confirmation (e.g., "Clicking the download button, Boss").
    - **Low (<0.7)**: Asks for clarification to avoid misclicks.
- **Visual Validation**: The system takes a follow-up screenshot after every interaction to verify the action was successful.

---

## 📡 Event Integration

The system uses the **Event Bus** for coordination:
- `VisualReferenceResolved`: Published when a spoken reference is successfully mapped to a screen target.
- `UIElementDetected`: Published when the Vision Agent identifies new interactive elements.
- `MultimodalActionCompleted`: Published after a successful grounded interaction.

---

**See Also:**
- [Vision System](VISION_SYSTEM.md) — Screen analysis
- [Event Bus Architecture](EVENT_BUS.md) — Communication logic
- [Conversational Continuity](CONVERSATIONAL_CONTINUITY.md) — Dialogue state
