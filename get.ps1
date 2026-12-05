# Espresso: download the latest app and open it (no admin, no Claude needed).
#   irm https://raw.githubusercontent.com/Alrayyanumar56/espresso-mac-rice/main/get.ps1 | iex
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$dir = Join-Path $env:LOCALAPPDATA 'Espresso'
New-Item -ItemType Directory -Force $dir | Out-Null
$exe = Join-Path $dir 'Espresso.exe'
Write-Host 'Downloading Espresso...' -ForegroundColor Yellow
Invoke-WebRequest 'https://github.com/Alrayyanumar56/espresso-mac-rice/releases/latest/download/Espresso.exe' -OutFile $exe -UseBasicParsing
Unblock-File $exe
$lnk = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Espresso.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk); $s.TargetPath = $exe; $s.Save()
Write-Host 'Opening Espresso. Pick what you want on the Setup screen and press Install.' -ForegroundColor Green
Start-Process $exe
