@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set "NODE_DIR=C:\Program Files\nodejs"
set "PATH=%NODE_DIR%;%PATH%"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
cd /d "%~dp0"

set "AUDIO=загрузки\test.mp3"
if not "%~1"=="" set "AUDIO=%~1"

echo === Test: Whisper + Cursor ===
echo Shag 1: rasshifrovka MP3 (Whisper)
echo Shag 2: kommentariy (Cursor API)
echo.
echo File: %AUDIO%
echo.

"%PY%" main.py --transcribe-only "%AUDIO%"
echo.
echo Exit code: %ERRORLEVEL%
pause
