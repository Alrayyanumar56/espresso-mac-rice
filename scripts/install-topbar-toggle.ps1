# Double-click the top bar to toggle clear glass (Omarchy-style). No admin; starts at login.
$ErrorActionPreference = 'Stop'
$py  = (Get-Command python).Source
$pyw = Join-Path (Split-Path $py) 'pythonw.exe'; if (!(Test-Path $pyw)) { $pyw = $py }
$dst = "$env:LOCALAPPDATA\Espresso"; New-Item -ItemType Directory -Force $dst | Out-Null
Copy-Item (Join-Path $PSScriptRoot '..\assets\topbar\topbar_toggle.py') $dst -Force
Set-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name EspressoTopbar -Value "`"$pyw`" `"$dst\topbar_toggle.py`""
Get-CimInstance Win32_Process -Filter "Name like 'python%'" | ? CommandLine -match 'topbar_toggle' | % { Stop-Process -Id $_.ProcessId -Force }
Start-Process $pyw -ArgumentList "`"$dst\topbar_toggle.py`"" -WindowStyle Hidden
Write-Output "Double-click the top bar to toggle clear glass."
