@echo off
title PLaMo Translate (close this window to stop)
cd /d "%~dp0"
py -3.11 plamo_server.py
pause
