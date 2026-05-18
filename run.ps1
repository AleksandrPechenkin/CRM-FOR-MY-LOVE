# Запуск агента (подставляет Node в PATH на время сессии)
$nodeDir = "C:\Program Files\nodejs"
if (Test-Path $nodeDir) {
    $env:Path = "$nodeDir;$env:Path"
}

Set-Location $PSScriptRoot

if ($args.Count -eq 0) {
    python main.py @args
} else {
    python main.py @args
}
