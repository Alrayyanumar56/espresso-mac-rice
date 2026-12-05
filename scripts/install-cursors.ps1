# macOS-style cursors (ful1e5/apple_cursor, GPL-3.0) for the current user. No admin needed.
$ErrorActionPreference = 'Stop'
$tmp = Join-Path $env:TEMP "espresso-cursors-$(Get-Random)"; New-Item -ItemType Directory $tmp | Out-Null
$rel = Invoke-RestMethod 'https://api.github.com/repos/ful1e5/apple_cursor/releases/latest'
$url = ($rel.assets | ? name -eq 'macOS-Windows.zip').browser_download_url
Invoke-WebRequest $url -OutFile "$tmp\c.zip" -UseBasicParsing
Expand-Archive "$tmp\c.zip" "$tmp\x" -Force
$src = Get-ChildItem "$tmp\x" -Directory | ? Name -match 'Regular' | Select -First 1
$dst = "$env:LOCALAPPDATA\Cursors\macOS"; New-Item -ItemType Directory -Force $dst | Out-Null
Copy-Item "$($src.FullName)\*" $dst -Force -Exclude *.inf,*.bat
$map = @{Arrow='Pointer.cur';Help='Help.cur';AppStarting='Work.ani';Wait='Busy.ani';Crosshair='Cross.cur';IBeam='Text.cur';NWPen='Handwriting.cur';No='Unavailiable.cur';SizeNS='Vert.cur';SizeWE='Horz.cur';SizeNWSE='Dng1.cur';SizeNESW='Dng2.cur';SizeAll='Move.cur';UpArrow='Alternate.cur';Hand='Link.cur';Pin='Pin.cur';Person='Person.cur'}
$k = 'HKCU:\Control Panel\Cursors'
foreach ($e in $map.GetEnumerator()) { Set-ItemProperty $k $e.Key "$dst\$($e.Value)" -Type ExpandString }
Set-ItemProperty $k '(default)' 'macOS'
Set-ItemProperty $k -Name 'Scheme Source' -Value 1 -Type DWord
Add-Type @"
using System; using System.Runtime.InteropServices;
public class EspressoCur { [DllImport("user32.dll")] public static extern bool SystemParametersInfo(uint a,uint b,IntPtr c,uint d); }
"@
# fWinIni must be 0 here: with 3 the call fails on recent builds
[EspressoCur]::SystemParametersInfo(0x57, 0, [IntPtr]::Zero, 0) | Out-Null
Remove-Item $tmp -Recurse -Force
Write-Output "macOS cursors installed to $dst"
