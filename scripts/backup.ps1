# Backup DB + media into backups\agms-YYYYMMDD-HHMMSS.zip (stops the app briefly for a consistent copy).
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
New-Item -ItemType Directory -Force backups | Out-Null
$out = "backups\agms-$(Get-Date -Format yyyyMMdd-HHmmss).zip"
docker compose stop app
Compress-Archive -Path data -DestinationPath $out
docker compose start app
Write-Host "Backup written to $out"
