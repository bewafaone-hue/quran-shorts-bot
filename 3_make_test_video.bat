@echo off
title New Era Trading - Make a test Short (no upload)
cd /d "%~dp0"
if not exist venv ( echo Run 1_setup.bat first. & pause & exit /b 1 )
call venv\Scripts\activate.bat
set PYTHONIOENCODING=utf-8
python upload_bot.py --no-upload
if not errorlevel 1 start "" "%~dp0output"
pause
