@echo off
rem Doppio click per avviare AGMS senza Docker. Con "start.bat rebuild" ricostruisce l'interfaccia.
if /i "%1"=="rebuild" (
  powershell -ExecutionPolicy Bypass -File "%~dp0scripts\start-local.ps1" -Rebuild
) else (
  powershell -ExecutionPolicy Bypass -File "%~dp0scripts\start-local.ps1"
)
pause
