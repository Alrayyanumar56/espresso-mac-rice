@echo off
:: Espresso optimizer - system part. Right-click > Run as administrator.
:: Only disables services that are safe to turn off. Undo: optimize-services-UNDO.cmd
net session >nul 2>&1 || (echo Please right-click this file and choose "Run as administrator". & pause & exit /b 1)

echo Stopping telemetry and unused services...
for %%S in (DiagTrack dmwappushservice MapsBroker RetailDemo) do (
  sc stop %%S >nul 2>&1
  sc config %%S start= disabled >nul
  echo   disabled %%S
)

echo Removing AMD User Experience Program (usage telemetry) from startup...
reg delete "HKLM\Software\Microsoft\Windows\CurrentVersion\Run" /v StartAUEP /f >nul 2>&1

echo Turning off Windows telemetry beyond the required minimum...
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\DataCollection" /v AllowTelemetry /t REG_DWORD /d 1 /f >nul

echo.
echo Done. Restart when convenient.
pause
