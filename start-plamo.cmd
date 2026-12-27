@echo off
title PLaMo Translate (close this window to stop)
cd /d "%~dp0"
if exist installed (viewer\.venv\Scripts\python.exe -X utf8 plamo_server.py %*) else py -3.11 plamo_server.py %*
if "%1"=="reader" if not errorlevel 1 exit
pause
