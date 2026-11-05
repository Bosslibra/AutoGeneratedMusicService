# Start AGMS without Docker (Windows). Data goes to .\data (same folder Docker would use).
param([switch]$Rebuild)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
Set-Location $root

if (-not (Test-Path backend\.venv)) {
    python -m venv backend\.venv
    backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
}
if ($Rebuild -or -not (Test-Path backend\static\index.html)) {
    Push-Location frontend
    npm install
    npm run build
    Pop-Location
    if (Test-Path backend\static) { Remove-Item backend\static -Recurse -Force }
    Copy-Item frontend\dist backend\static -Recurse
}

$env:AGMS_DATA_DIR = Join-Path $root 'data'
$env:AGMS_STATIC_DIR = Join-Path $root 'backend\static'
if (-not $env:AGMS_DEFAULT_PROVIDER) { $env:AGMS_DEFAULT_PROVIDER = 'demo' }
if (-not $env:AGMS_ACESTEP_URL) { $env:AGMS_ACESTEP_URL = 'http://127.0.0.1:8001' }

$port = if ($env:AGMS_PORT) { $env:AGMS_PORT } else { '8080' }
Set-Location backend
Write-Host "AGMS: http://localhost:$port   (provider: $env:AGMS_DEFAULT_PROVIDER)   Ctrl+C per fermare"
Start-Job -ArgumentList $port { param($p) Start-Sleep 4; Start-Process "http://localhost:$p" } | Out-Null
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port $port
