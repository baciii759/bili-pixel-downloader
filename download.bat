@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
title Bili Downloader - Command Line

if not exist ".venv\Scripts\python.exe" (
    call setup.bat
    if errorlevel 1 exit /b 1
)

".venv\Scripts\python.exe" -m bilidownloader.cli %*
echo.
pause
