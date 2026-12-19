@echo off
title New Era Trading - Quran Shorts Dashboard
cd /d "%~dp0"
if not exist venv ( echo Run 1_setup.bat first. & pause & exit /b 1 )
call venv\Scripts\activate.bat
set PYTHONIOENCODING=utf-8
start "" http://127.0.0.1:5000
python dashboard.py
pause
