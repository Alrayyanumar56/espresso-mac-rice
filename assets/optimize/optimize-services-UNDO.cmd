@echo off
:: Restores the services changed by optimize-services-ADMIN.cmd. Run as administrator.
net session >nul 2>&1 || (echo Please right-click this file and choose "Run as administrator". & pause & exit /b 1)
sc config DiagTrack start= auto >nul & sc start DiagTrack >nul 2>&1
sc config dmwappushservice start= demand >nul
sc config MapsBroker start= delayed-auto >nul
sc config RetailDemo start= demand >nul
reg add "HKLM\Software\Microsoft\Windows\CurrentVersion\Run" /v StartAUEP /t REG_SZ /d "\"C:\Program Files\AMD\Performance Profile Client\AUEPMaster.exe\"" /f >nul
reg delete "HKLM\SOFTWARE\Policies\Microsoft\Windows\DataCollection" /v AllowTelemetry /f >nul 2>&1
echo Restored. Restart when convenient.
pause
