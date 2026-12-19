@echo off
title New Era Trading - Quran Shorts Bot - Setup
cd /d "%~dp0"
echo ==========================================================
echo   New Era Trading - Quran Shorts Bot - One-time setup
echo ==========================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [X] Python is not installed.
  echo     Install it from https://www.python.org/downloads/
  echo     IMPORTANT: tick "Add python.exe to PATH" during install.
  pause & exit /b 1
)

if not exist venv (
  echo Creating a private Python folder ^(venv^)...
  python -m venv venv
)
call venv\Scripts\activate.bat
echo Installing packages ^(1-3 minutes^)...
python -m pip install --upgrade pip >nul
pip install -r requirements.txt
if errorlevel 1 ( echo [X] Package install failed. & pause & exit /b 1 )

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo.
  echo FFmpeg not found - installing it with winget...
  winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
  echo.
  echo If FFmpeg was just installed, CLOSE this window and open it again before making videos.
) else (
  echo [OK] FFmpeg found.
)

if not exist .env (
  copy .env.example .env >nul
  echo [OK] Created .env - open it with Notepad and paste your PEXELS_API_KEY.
)

echo.
echo Setup finished. Next: double-click 2_start_dashboard.bat
pause
