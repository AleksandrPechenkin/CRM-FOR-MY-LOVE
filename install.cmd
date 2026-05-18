@echo off
chcp 65001 >nul
setlocal

set "NODE_DIR=C:\Program Files\nodejs"
set "NPM=%NODE_DIR%\npm.cmd"

REM Python (часто не в PATH после установки)
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not exist "%PY%" set "PY=python"

if not exist "%NPM%" (
  echo Node.js не найден в %NODE_DIR%
  echo Установите: winget install OpenJS.NodeJS.LTS
  exit /b 1
)

cd /d "%~dp0"
set "PATH=%NODE_DIR%;%PATH%"
if exist "%LOCALAPPDATA%\Programs\Python\Python312" set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"

echo === npm install ===
call "%NPM%" install
if errorlevel 1 exit /b 1

echo.
echo === Python ===
"%PY%" --version >nul 2>&1
if errorlevel 1 (
  echo Python не найден. Установите: winget install Python.Python.3.12
  goto :done
)
"%PY%" --version
"%PY%" -m pip install -r requirements.txt -q
"%PY%" -m playwright install chromium

:done
echo.
echo Готово. Запуск: .\run.cmd --dry-run
echo В .env: NPX_PATH=%NODE_DIR%\npx.cmd
endlocal
exit /b 0
