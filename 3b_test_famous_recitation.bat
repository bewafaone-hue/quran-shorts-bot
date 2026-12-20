@echo off
title Make a test famous-recitation Short (no upload)
cd /d "%~dp0"
if not exist venv ( echo Run 1_setup.bat first. & pause & exit /b 1 )
call venv\Scripts\activate.bat
set PYTHONIOENCODING=utf-8
pip install -q -r requirements.txt
python upload_bot.py --no-upload --mode famous
if not errorlevel 1 start "" "%~dp0output"
pause
