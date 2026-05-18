@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%PATH%;C:\Program Files\Git\cmd"

where git >nul 2>&1 || (echo Git ne naiden & pause & exit /b 1)
where gh >nul 2>&1 || (echo GitHub CLI ne naiden & pause & exit /b 1)

echo === GitHub: proverka vhoda ===
gh auth status
if errorlevel 1 (
  echo.
  echo Snachala: gh auth login
  pause
  exit /b 1
)

set /p REPO="Imya repozitoriya [oz-crm-agent]: "
if "%REPO%"=="" set REPO=oz-crm-agent

echo.
echo Sozdanie repozitoriya i push...
gh repo create %REPO% --private --source=. --remote=origin --push
echo.
pause
