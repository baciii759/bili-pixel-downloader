@echo off
setlocal
cd /d "%~dp0"
title Bili Downloader - Setup

set "PYTHON=python"
py -3 --version >nul 2>nul
if not errorlevel 1 set "PYTHON=py -3"

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating Python environment...
    %PYTHON% -m venv .venv
    if errorlevel 1 goto :error
) else (
    echo [1/3] Python environment already exists.
)

echo [2/3] Updating installer...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --upgrade pip
if errorlevel 1 goto :error

echo [3/3] Installing downloader components...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :error

echo.
echo Setup complete. You can start the app now.
exit /b 0

:error
echo.
echo Setup failed. Check your network connection and Python installation.
pause
exit /b 1
