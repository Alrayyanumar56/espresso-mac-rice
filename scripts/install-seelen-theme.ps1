# Install the Espresso Liquid Glass theme + settings into Seelen UI and restart it.
# Requires Seelen UI (winget install Seelen.SeelenUI) to have been launched once.
param([string]$Assets = (Join-Path $PSScriptRoot '..\assets\seelen'))
$ErrorActionPreference = 'Stop'
$root = "$env:APPDATA\com.seelen.seelen-ui"
if (!(Test-Path $root)) { throw "Seelen UI data folder not found. Launch Seelen UI once, then rerun." }
$theme = "$root\themes\espresso"
if (Test-Path $theme) { Copy-Item $theme "$root\espresso-backup-$(Get-Date -Format yyyyMMddHHmmss)" -Recurse }
New-Item -ItemType Directory -Force "$theme\styles" | Out-Null
Copy-Item "$Assets\theme\metadata.yml" $theme -Force
Copy-Item "$Assets\theme\styles\*.css" "$theme\styles" -Force
if (Test-Path "$root\settings.json") { Copy-Item "$root\settings.json" "$root\settings.backup.json" -Force }
Copy-Item "$Assets\settings.json" "$root\settings.json" -Force

$app = (Get-StartApps | ? Name -eq 'Seelen UI' | Select -First 1).AppID
Stop-Process -Name seelen-ui -Force -ErrorAction SilentlyContinue
Start-Sleep 2
if ($app) { Start-Process "shell:AppsFolder\$app" }
Write-Output "Seelen theme installed; Seelen restarted (~15 s to come up)."
