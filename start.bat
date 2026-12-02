@echo off
setlocal
cd /d "%~dp0"
title Bili Downloader

if not exist ".venv\Scripts\pythonw.exe" (
    call setup.bat
    if errorlevel 1 exit /b 1
)

start "" ".venv\Scripts\pythonw.exe" "%~dp0app.py"
exit /b 0
