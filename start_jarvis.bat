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

:: The dashboard server starts FIRST during boot (before any dialogue), so the
:: browser only needs to wait for the port to answer, not for a fixed delay.
:: Poll up to ~20s, then open it regardless (the page reconnects by itself).
start "" /min powershell -NoProfile -WindowStyle Hidden -Command ^
  "$u='%DASH_URL%'; $h='http://127.0.0.1:8080/dashboard/status';" ^
  "for($i=0; $i -lt 40; $i++){ try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 $h | Out-Null; break } catch { Start-Sleep -Milliseconds 500 } };" ^
  "Start-Process $u"

echo [JARVIS] Using Python: %VENV_PYTHON%
echo [JARVIS] Dashboard opens at %DASH_URL% as soon as the server is up.
echo.

:: Run JARVIS in this window (it starts the dashboard server internally).
"%VENV_PYTHON%" "%PROJECT_DIR%jarvis.py" %*

if not "%JARVIS_NO_PAUSE%"=="" goto :eof
pause
