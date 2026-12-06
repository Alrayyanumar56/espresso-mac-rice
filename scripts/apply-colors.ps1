# Espresso: dark mode, latte accent palette, neutral title bars, wallpaper and lock screen.
# No admin needed. Backs up the touched registry keys the first time it runs (never overwrites that backup).
param(
  [string]$Wallpaper = "$env:USERPROFILE\Pictures\Wallpapers\coffee-waves.jpg",
  [string]$BackupDir = "$env:USERPROFILE\Documents\espresso-backup"
)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $BackupDir | Out-Null
foreach ($k in 'HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize',
               'HKCU\Software\Microsoft\Windows\DWM',
               'HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent',
               'HKCU\Control Panel\Cursors',
               'HKCU\Control Panel\Desktop') {
  $name = ($k -split '\\')[-1]
  # write-once: the first export holds the user's own Windows settings; re-running Setup must not
  # replace it with Espresso's (that would make "undo" put Espresso back)
  if (!(Test-Path "$BackupDir\$name.reg")) { reg export $k "$BackupDir\$name.reg" /y 2>$null | Out-Null }
}

# Dark mode + transparency; accent NOT painted on taskbar/title bars (colored title bars look dated)
$p = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
Set-ItemProperty $p AppsUseLightTheme 0; Set-ItemProperty $p SystemUsesLightTheme 0
Set-ItemProperty $p EnableTransparency 1; Set-ItemProperty $p ColorPrevalence 0

# Accent palette light -> dark (RGBA x8); accent = latte #C8A27A
$a = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent'
if (!(Test-Path $a)) { New-Item $a -Force | Out-Null }
$hex = 'F0DFC8','E6CBA8','D6B48E','C8A27A','A47B55','7A5238','4E3424','8B5E3C'
$bytes = foreach ($h in $hex) { [Convert]::ToByte($h.Substring(0,2),16); [Convert]::ToByte($h.Substring(2,2),16); [Convert]::ToByte($h.Substring(4,2),16); 0 }
Set-ItemProperty $a AccentPalette ([byte[]]$bytes) -Type Binary
Set-ItemProperty $a AccentColorMenu 0xFF7AA2C8 -Type DWord     # ABGR of #C8A27A
Set-ItemProperty $a StartColorMenu 0xFF24344E -Type DWord
$d = 'HKCU:\Software\Microsoft\Windows\DWM'
Set-ItemProperty $d AccentColor 0xFF7AA2C8 -Type DWord
Set-ItemProperty $d ColorizationColor 0xC4C8A27A -Type DWord
Set-ItemProperty $d ColorizationAfterglow 0xC4C8A27A -Type DWord
Set-ItemProperty $d ColorPrevalence 0 -Type DWord

# Wallpaper (fill)
Add-Type @"
using System.Runtime.InteropServices;
public class EspressoWall { [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int SystemParametersInfo(int a,int b,string c,int d); }
"@
Set-ItemProperty 'HKCU:\Control Panel\Desktop' WallpaperStyle 10
Set-ItemProperty 'HKCU:\Control Panel\Desktop' TileWallpaper 0
[EspressoWall]::SystemParametersInfo(20, 0, $Wallpaper, 3) | Out-Null

# Lock screen (per-user WinRT API, no admin)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask  = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$asTaskA = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] | Out-Null
[Windows.System.UserProfile.LockScreen,Windows.System.UserProfile,ContentType=WindowsRuntime] | Out-Null
$t = $asTask.MakeGenericMethod([Windows.Storage.StorageFile]).Invoke($null, @([Windows.Storage.StorageFile]::GetFileFromPathAsync($Wallpaper))); $t.Wait()
$asTaskA.Invoke($null, @([Windows.System.UserProfile.LockScreen]::SetImageFileAsync($t.Result))).Wait()

Write-Output "Colors, wallpaper and lock screen applied. Restart Explorer to refresh the accent everywhere. Backup: $BackupDir"
