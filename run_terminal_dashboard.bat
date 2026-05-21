@echo off
:: ─────────────────────────────────────────────────────────────────────────────
:: run_terminal_dashboard.bat — Launches J.A.R.V.I.S Terminal UI and Backend Bridge.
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

echo [TERMINAL] Starting J.A.R.V.I.S Terminal Console Bridge...
"%VENV_PYTHON%" "%PROJECT_DIR%web_bridge.py"
pause
