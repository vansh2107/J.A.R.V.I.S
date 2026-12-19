@echo off
:: ─────────────────────────────────────────────────────────────────────────────
:: start_jarvis.bat — ONE-CLICK LAUNCH.
:: Double-click this file and it will:
::   1. Open the JARVIS terminal (CLI) in this window
::   2. Open the web conversation dashboard in your browser
:: All system logs stay in the terminal; the browser shows only the chat.
:: ─────────────────────────────────────────────────────────────────────────────

setlocal

set "PROJECT_DIR=%~dp0"
set "VENV_PYTHON=%PROJECT_DIR%.venv\Scripts\python.exe"
set "DASH_URL=http://127.0.0.1:8080/dashboard/chat"

:: Verify venv exists
if not exist "%VENV_PYTHON%" (
    echo [ERROR] venv not found at %VENV_PYTHON%
    echo Run: python -m venv .venv  ^&^&  .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

:: Open the dashboard in the browser AFTER a short delay, so the JARVIS server
:: (port 8080) has time to come up. Runs hidden; the main window keeps the CLI.
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 10; Start-Process '%DASH_URL%'"

echo [JARVIS] Using Python: %VENV_PYTHON%
echo [JARVIS] Dashboard will open at %DASH_URL% in ~10 seconds.
echo.

:: Run JARVIS in this window (it starts the dashboard server internally).
"%VENV_PYTHON%" "%PROJECT_DIR%jarvis.py" %*

if not "%JARVIS_NO_PAUSE%"=="" goto :eof
pause
