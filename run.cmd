@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
setlocal

set "NODE_DIR=C:\Program Files\nodejs"
if exist "%NODE_DIR%\node.exe" set "PATH=%NODE_DIR%;%PATH%"

set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not exist "%PY%" set "PY=python"
if exist "%LOCALAPPDATA%\Programs\Python\Python312" set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"

cd /d "%~dp0"

if "%~1"=="" (
  "%PY%" main.py
) else (
  "%PY%" main.py %*
)

endlocal
exit /b %ERRORLEVEL%
