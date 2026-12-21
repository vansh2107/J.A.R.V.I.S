@echo off
REM Auto-refresh Google OAuth tokens weekly
REM Run this via Windows Task Scheduler

cd /d "C:\testing\JARVIS"

REM Set env var to allow silent refresh without browser popups
set GOOGLE_INTERACTIVE_AUTH=0

REM Run the refresh command (will silently refresh if tokens have refresh_token)
.venv\Scripts\python -m integrations.google.auth --reauth all

echo Token refresh completed at %date% %time%
