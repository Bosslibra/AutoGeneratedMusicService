# Restore a backup: .\scripts\restore.ps1 backups\agms-XXXX.zip  (replaces .\data, keeps the old one)
param([Parameter(Mandatory)][string]$Backup)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
docker compose stop app
if (Test-Path data) { Rename-Item data "data.before-restore-$(Get-Date -Format yyyyMMdd-HHmmss)" }
Expand-Archive -Path $Backup -DestinationPath .
docker compose start app
Write-Host "Restored from $Backup"
