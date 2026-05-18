# Установка зависимостей (работает без npm в PATH)
$ErrorActionPreference = "Stop"

$nodeDirs = @(
    "C:\Program Files\nodejs",
    "${env:ProgramFiles(x86)}\nodejs",
    "$env:LOCALAPPDATA\Programs\nodejs"
)

$npm = $null
foreach ($dir in $nodeDirs) {
    $candidate = Join-Path $dir "npm.cmd"
    if (Test-Path $candidate) {
        $npm = $candidate
        $nodeDir = $dir
        break
    }
}

if (-not $npm) {
    Write-Host "Node.js не найден. Установите: winget install OpenJS.NodeJS.LTS" -ForegroundColor Red
    Write-Host "Или скачайте: https://nodejs.org/" -ForegroundColor Yellow
    exit 1
}

Write-Host "Node: $(Join-Path $nodeDir 'node.exe')" -ForegroundColor Green
Write-Host "npm:  $npm" -ForegroundColor Green

$projectRoot = $PSScriptRoot
Set-Location $projectRoot

Write-Host "`n>>> npm install ..." -ForegroundColor Cyan
& $npm install
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Добавить Node в PATH пользователя (если ещё нет)
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($userPath -notlike "*$nodeDir*") {
    Write-Host "`n>>> Добавляю Node.js в PATH пользователя ..." -ForegroundColor Cyan
    $newPath = if ($userPath) { "$userPath;$nodeDir" } else { $nodeDir }
    [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
    $env:Path = "$env:Path;$nodeDir"
    Write-Host "Готово. Перезапустите терминал — после этого команда 'npm' будет работать." -ForegroundColor Green
} else {
    Write-Host "`nNode.js уже в PATH пользователя." -ForegroundColor Green
}

# Подсказка для .env
$envFile = Join-Path $projectRoot ".env"
$example = "NPX_PATH=$nodeDir\npx.cmd"
if (Test-Path $envFile) {
    $content = Get-Content $envFile -Raw -ErrorAction SilentlyContinue
    if ($content -notmatch "NPX_PATH") {
        Add-Content $envFile "`n$example"
        Write-Host "В .env добавлено: $example" -ForegroundColor Green
    }
} else {
    Copy-Item (Join-Path $projectRoot ".env.example") $envFile -ErrorAction SilentlyContinue
    if (Test-Path $envFile) {
        Add-Content $envFile "`n$example"
    }
}

Write-Host "`n>>> Python зависимости ..." -ForegroundColor Cyan
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
    & python -m pip install -r requirements.txt -q
    & python -m playwright install chromium
} else {
    Write-Host "Python не в PATH — установите Python 3.12 и выполните:" -ForegroundColor Yellow
    Write-Host "  pip install -r requirements.txt" -ForegroundColor Yellow
    Write-Host "  playwright install chromium" -ForegroundColor Yellow
}

Write-Host "`nУстановка завершена." -ForegroundColor Green
