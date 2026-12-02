@echo off
setlocal
cd /d "%~dp0"
title Bili Downloader - Build

if not exist ".venv\Scripts\python.exe" (
    call setup.bat
    if errorlevel 1 exit /b 1
)

echo [1/2] Installing PyInstaller...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check pyinstaller
if errorlevel 1 goto :error

echo [2/2] Building standalone Windows app...
".venv\Scripts\pyinstaller.exe" ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "Bili下载器" ^
    --icon "assets\icon.ico" ^
    --add-data "assets;assets" ^
    --collect-all imageio_ffmpeg ^
    --collect-all yt_dlp ^
    app.py
if errorlevel 1 goto :error

echo.
echo Build complete: dist\Bili下载器.exe
pause
exit /b 0

:error
echo.
echo Build failed.
pause
exit /b 1
