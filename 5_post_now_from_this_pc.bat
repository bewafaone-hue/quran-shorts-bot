@echo off
title New Era Trading - Make AND upload a Short now
cd /d "%~dp0"
if not exist venv ( echo Run 1_setup.bat first. & pause & exit /b 1 )
echo This will make a video and UPLOAD it to YouTube.
echo Note: posted_log.json changes on this PC - push it to GitHub afterwards
echo so the scheduled bot does not repeat these verses.
set /p ok=Type Y and press Enter to continue: 
if /i not "%ok%"=="Y" exit /b
call venv\Scripts\activate.bat
set PYTHONIOENCODING=utf-8
python upload_bot.py
pause
