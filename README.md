# ☕ Espresso Mac Rice for Windows 11

Created by **Alrayyan Umar**, built with Claude Code.

A Claude Code skill that turns Windows 11 into a polished, macOS-style desktop with
coffee accents and a liquid-glass UI.

![Espresso desktop](assets/wallpaper/coffee-waves.jpg)

**What you get**
- macOS-style top menu bar and a frosted dock with magnification, bounce and auto-hide (Seelen UI)
- Frosted-glass File Explorer (ExplorerBlurMica)
- Latte accent, dark mode, neutral title bars, custom coffee wave wallpaper + lock screen
- macOS cursors, Spotlight-style launcher (Flow Launcher, Alt+Space), spacebar preview (QuickLook)
- Espresso themes for Windows Terminal, PowerShell prompt (Oh My Posh), fastfetch, VS Code, Chrome
- Desktop app shelves + big clock widgets (Rainmeter) — a clean desktop where every app stays visible
- Optional animated Wallpaper Engine wallpaper
- A conservative startup/services clean-up (with undo)

## Install the skill
```powershell
git clone https://github.com/Alrayyanumar56/espresso-mac-rice "$HOME\.claude\skills\espresso-mac-rice"
```
Then in Claude Code: **"apply the espresso mac rice"**. Claude walks through it step by step,
hands you the few admin steps (Explorer glass, Rainmeter, services) to run yourself, and
builds desktop shelves from *your* shortcuts.

## Requirements
Windows 11, winget, Python 3 with Pillow + numpy, Claude Code.

## Credits & licences
Seelen UI · ExplorerBlurMica (LGPL-3.0, Maplespe) · apple_cursor (GPL-3.0, ful1e5) ·
Flow Launcher (MIT; Espresso theme derived from its "Darker" theme) · Rainmeter (GPL-2.0) ·
Oh My Posh · fastfetch. Third-party tools are downloaded from their official sources, not bundled.
Theme files, scripts and wallpaper in this repo: MIT © Alrayyan Umar.
