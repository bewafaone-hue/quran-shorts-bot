@echo off
title New Era Trading - Connect YouTube
cd /d "%~dp0"
if not exist venv ( echo Run 1_setup.bat first. & pause & exit /b 1 )
call venv\Scripts\activate.bat
python get_youtube_token.py
pause
