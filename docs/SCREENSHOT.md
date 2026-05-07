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

The feature is implemented as a single module-level helper `_take_screenshot()` in `jarvis.py`, called from two places:

- **`ActionExecutor.execute_manual()`** — triggered by manual keyword detection (`"screenshot"`, `"take screenshot"`, etc.)
- **`ActionExecutor.execute()`** — triggered when the AI router returns `intent == "screenshot"`

The HUD hide/restore uses two methods added to `JarvisHUD`:

```python
shared_hud.hide_for_screenshot()    # withdraw() via after()
shared_hud.restore_after_screenshot()  # deiconify() via after()
```

`_take_screenshot()` calls `root.withdraw()` / `root.deiconify()` directly (synchronously) rather than via `after()`, because it needs to block until the hide is complete before sleeping and capturing.

---

## Dependencies

Uses `pyautogui.screenshot()` — already in `requirements.txt`. No new dependencies.

---

**See also:**
- [Architecture](ARCHITECTURE.md) — Command pipeline
- [Examples](EXAMPLES.md) — Real-world usage
