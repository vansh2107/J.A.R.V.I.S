# Screenshot

JARVIS can capture the full screen on command and save it automatically. The JARVIS HUD overlay is excluded from every screenshot.

---

## Commands

| Say | Action |
|-----|--------|
| `take screenshot` | Capture and save the screen |
| `take a screenshot` | Same |
| `capture screen` | Same |
| `screenshot this` | Same |
| `screenshot` | Same |

---

## How It Works

```
User: take screenshot

1. HUD window is hidden (withdraw)
2. Tk event loop flushes the hide (update_idletasks)
3. 150 ms pause — compositor removes HUD from frame buffer
4. pyautogui.screenshot() captures the full screen
5. HUD is restored immediately (deiconify)
6. Image saved to screenshots/screenshot_YYYY-MM-DD_HH-MM-SS.png

JARVIS: Screenshot captured, Boss. Saved as screenshot_2026-05-06_14-32-11.png
```

The HUD is **always restored** — even if the capture or save fails.  
Active app focus is **never stolen** during capture.

---

## Output

Screenshots are saved in the `screenshots/` folder inside the JARVIS directory:

```
J.A.R.V.I.S/
└── screenshots/
    ├── screenshot_2026-05-06_14-32-11.png
    ├── screenshot_2026-05-06_15-01-44.png
    └── ...
```

The folder is created automatically on first use.

Filename format: `screenshot_YYYY-MM-DD_HH-MM-SS.png`

---

## Behaviour

| Scenario | Result |
|----------|--------|
| Normal capture | HUD hidden → capture → HUD restored → file saved → confirmed |
| Capture fails | HUD restored → "Screenshot capture failed, Boss." |
| Save fails | HUD restored → "Screenshot captured but could not be saved, Boss." |
| HUD not running | Capture proceeds without hide/restore step |

---

## Architecture

The screenshot capability is now managed by the **VisionAgent**.

- **VisionAgent**: Provides high-level capture actions (`capture`, `analyze_screen`).
- **ActionAgent**: Can trigger a simple capture via `VisionAgent`.
- **HUD Integration**: The HUD continues to hide automatically during capture to ensure it is not visible in the screenshot.

---

## Storage & Implementation

- **Logic**: `vision/screen.py` and `vision/memory.py`
- **Agent**: `agents/vision_agent.py`

---

**See also:**
- [Vision System](VISION_SYSTEM.md) — advanced real-time awareness and OCR
- [Architecture](ARCHITECTURE.md) — Command pipeline
