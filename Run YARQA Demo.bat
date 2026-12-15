@echo off
title YARQA Demo - full pipeline run
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_demo.ps1"
echo.
pause
