# Espresso RGB sync for Corsair iCUE devices: installs the SDK bindings, copies the
# background script, starts it now and at every login (no admin, no console window).
# Remove: delete HKCU\...\Run\EspressoRGB and stop the pythonw process.
param([switch]$Static)
$ErrorActionPreference = 'Stop'
if (!(Get-Process iCUE -ErrorAction SilentlyContinue)) { Write-Warning "iCUE isn't running. Start iCUE first (the script waits for it anyway)." }
python -m pip install --user --quiet cuesdk
$py  = (Get-Command python).Source
$pyw = Join-Path (Split-Path $py) 'pythonw.exe'
if (!(Test-Path $pyw)) { $pyw = $py }
$dst = "$env:LOCALAPPDATA\Espresso"; New-Item -ItemType Directory -Force $dst | Out-Null
Copy-Item (Join-Path $PSScriptRoot '..\assets\rgb\espresso_rgb.py') $dst -Force
$args = if ($Static) { ' --static' } else { '' }
$cmd = "`"$pyw`" `"$dst\espresso_rgb.py`"$args"
Set-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name EspressoRGB -Value $cmd
Get-CimInstance Win32_Process -Filter "Name like 'python%'" | ? CommandLine -match 'espresso_rgb' | % { Stop-Process -Id $_.ProcessId -Force }
Start-Process $pyw -ArgumentList "`"$dst\espresso_rgb.py`"$args" -WindowStyle Hidden
Write-Output "Espresso RGB running and set to start at login."

# Redragon M601-RGB (USB 258A:1007): colours are written into the mouse once, nothing keeps running.
if (Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | ? InstanceId -match 'VID_258A&PID_1007') {
  python -m pip install --user --quiet hidapi
  Copy-Item (Join-Path $PSScriptRoot '..\assets\rgb\redragon_m601.py') $dst -Force
  python "$dst\redragon_m601.py"
  Write-Output "Redragon M601 set. Undo: python `"$dst\redragon_m601.py`" --restore"
}
