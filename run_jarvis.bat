@echo off
:: ─────────────────────────────────────────────────────────────────────────────
:: run_jarvis.bat — Always launches JARVIS with the project .venv Python.
:: Double-click this file or run it from a terminal instead of `python jarvis.py`
:: ─────────────────────────────────────────────────────────────────────────────

setlocal

set "PROJECT_DIR=%~dp0"
set "VENV_PYTHON=%PROJECT_DIR%.venv\Scripts\python.exe"

:: Verify venv exists
if not exist "%VENV_PYTHON%" (
    echo [ERROR] venv not found at %VENV_PYTHON%
    echo Run: python -m venv .venv  ^&^&  .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

echo [JARVIS] Using Python: %VENV_PYTHON%
"%VENV_PYTHON%" "%PROJECT_DIR%jarvis.py" %*

:: Pause only when launched interactively (double-click). web_bridge.py sets
:: JARVIS_NO_PAUSE=1 because a hidden window would block on pause forever,
:: leaving a zombie cmd.exe behind after JARVIS exits.
if not "%JARVIS_NO_PAUSE%"=="" goto :eof
pause

