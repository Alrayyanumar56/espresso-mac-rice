# ☕ Espresso Mac Rice for Windows 11

Created by **Alrayyan Umar**, built with Claude Code.

Make Windows 11 look like a polished MacBook with frosted "liquid glass", 11 colour themes,
and let **Claude do all the work for you**.

<p align="center">
  <a href="https://github.com/Alrayyanumar56/espresso-mac-rice/releases/latest/download/EspressoSetup.exe"><img alt="Download Espresso Setup" src="https://img.shields.io/badge/%E2%AC%87%EF%B8%8F%20Download-Espresso%20Setup-C8A27A?style=for-the-badge&labelColor=1A120E"></a>
  &nbsp;
  <a href="#-option-b-one-line-install"><img alt="One-line install" src="https://img.shields.io/badge/%E2%9A%A1%20One--line-install-A47B55?style=for-the-badge&labelColor=1A120E"></a>
  &nbsp;
  <a href="https://github.com/Alrayyanumar56/espresso-mac-rice/releases/latest/download/Espresso.Studio.exe"><img alt="Espresso Studio" src="https://img.shields.io/badge/%F0%9F%8E%A8%20Espresso-Studio%20app-6F4E37?style=for-the-badge&labelColor=1A120E"></a>
</p>

![All themes](assets/wallpaper/themes-preview.jpg)

## What you get

| | |
|---|---|
| 🧭 **Mac-style top bar + dock** | Floating glass top bar (**double-click it** to go clear, Omarchy-style) and a frosted dock that magnifies and bounces like macOS |
| 🪟 **Frosted File Explorer** | Real blurred glass behind Explorer |
| 🎭 **11 themes, one click** | Espresso, Matcha, Midnight, Rosé, Lavender, Graphite, Ocean, Ember, Crimson, Forest, Frost |
| 🖼️ **Wallpapers** | Waves, Aurora and Minimal styles in every theme's colours, or your own pictures |
| 🎨 **Espresso Studio app** | Switch themes and wallpapers, and edit your desktop app panels, in one window |
| 🧩 **Clean desktop with widgets** | Big clock, system stats, and glass panels holding *all* your apps (nothing gets lost) |
| 🖱️ **Mac cursors & shortcuts** | macOS pointers, Spotlight search on **Alt + Space**, spacebar file preview |
| 💻 **Matching apps** | Windows Terminal, PowerShell, VS Code, Flow Launcher, Chrome |
| 🌈 **RGB sync** | Corsair keyboards and the Redragon M601 mouse follow the theme |
| ⚡ **Speed-up (optional)** | Turns off junk that slows startup, with an undo |

---

## 🚀 Install

You need **Windows 11** and a **paid Claude plan** (Claude Code isn't included in the free plan).
Claude does the actual setup; the installer just gets everything ready.

### Option A: Download and double-click (easiest)
1. Click the **Download Espresso Setup** button above.
2. Open `EspressoSetup.exe`. Windows may say *"Windows protected your PC"* because the app
   is new and unsigned: click **More info → Run anyway**.
3. A window opens and installs Git, this skill and Claude Code (whatever is missing),
   then starts Claude. Sign in if asked.
4. Claude sets up your PC. When a blue **User Account Control** box appears, click **Yes**.
   Can't see it? Press **Alt + Tab**.

### Option B: One-line install
Open **PowerShell** (Start → type `PowerShell` → Enter), paste this and press Enter:

```powershell
irm https://raw.githubusercontent.com/Alrayyanumar56/espresso-mac-rice/main/install.ps1 | iex
```

It does exactly what the setup app does. You can [read the script](install.ps1) first.

### Option C: Manual (if you already use Claude Code)
```powershell
git clone https://github.com/Alrayyanumar56/espresso-mac-rice "$HOME\.claude\skills\espresso-mac-rice"
claude "apply the espresso mac rice"
```

> **What's a "skill"?** A folder of instructions Claude Code can follow. Once it's in
> `~/.claude/skills`, asking Claude for "the espresso mac rice" makes it follow this recipe
> on *your* PC, with your apps and your screens.

---

## 🎨 Espresso Studio: change things without typing

Open **Espresso Studio** from the Start menu (or press **Alt + Space** and type `studio`).

- **Themes:** click a theme; everything recolours in about 20 seconds.
- **Wallpapers:** pick Waves, Aurora or Minimal for your theme, or **Add a picture** of your own.
- **Desktop:** the app panels on your desktop.
  - **＋ Add** on a panel → search your installed apps, or paste the path of any `.exe`
    (handy for games).
  - Drag apps between panels, click a name to rename, **✕** to remove.
  - **＋ New panel** for another group, then **Save & rebuild panels**.

Prefer typing? `theme midnight` in PowerShell, or ask Claude *"switch to the ocean theme"*.
Make your own theme by adding a line to `themes/themes.json` with a `hue` (0-360) and a
`sat` (colour strength), then pick it in the Studio.

---

## 🫧 Clear top bar
Double-click an empty spot on the top bar to fade its glass away (text floats on your wallpaper).
Double-click again to bring the glass back. It remembers your choice, even across theme switches.
Claude sets this up for you; to do it yourself run `scripts/install-topbar-toggle.ps1`.

---

## 🌈 RGB sync

Ask Claude **"set up the espresso RGB sync"**, or run:

```powershell
powershell -ExecutionPolicy Bypass -File "$HOME\.claude\skills\espresso-mac-rice\scripts\install-rgb.ps1"
```

- **Corsair (iCUE):** a slowly drifting gradient in your theme's colours that starts with Windows.
  Needs iCUE open. Add `-Static` for a still gradient.
- **Redragon M601-RGB:** a 5-LED gradient saved into the mouse itself. Your DPI and buttons
  are left untouched, and the original settings are backed up
  (undo: `python %LOCALAPPDATA%\Espresso\redragon_m601.py --restore`).
- **Other brands:** set a static colour of **R 255 · G 150 · B 60** in that brand's app.
- Both follow the theme when you switch.

---

## ↩️ Undo anything

| To undo | Do this |
|---|---|
| Colours / cursors / wallpaper | Double-click the `.reg` files in `Documents\espresso-backup` |
| Explorer glass | Run `uninstall.cmd` in `%LOCALAPPDATA%\ExplorerBlurMica` |
| Startup clean-up | Task Manager → Startup apps → turn items back on |
| Service tweaks | Run `optimize-services-UNDO.cmd` as administrator |
| Desktop icons | Right-click the desktop → View → Show desktop icons |
| Dock / top bar | Quit **Seelen UI** from its tray icon |
| Mouse lighting | `python %LOCALAPPDATA%\Espresso\redragon_m601.py --restore` |

## ❓ Common problems

- **Close/minimize buttons slide under the top bar:** this happens after Explorer restarts.
  Quit and reopen Seelen UI, or ask Claude to "fix the top bar".
- **Widgets don't appear:** make sure Rainmeter is running (Start → Rainmeter).
- **Dock doesn't come back over a full-screen app:** push the mouse to the very bottom edge and hold.
- **"Windows protected your PC" on the .exe:** it's unsigned; use **More info → Run anyway**,
  or use Option B instead.

## Credits & licences
Seelen UI · ExplorerBlurMica (LGPL-3.0, Maplespe) · apple_cursor (GPL-3.0, ful1e5) ·
Flow Launcher (MIT; Espresso theme derived from its "Darker" theme) · Rainmeter (GPL-2.0) ·
Corsair iCUE SDK (`cuesdk`) · Redragon M601 protocol from so1der/m601 (GPL-3.0) ·
Oh My Posh · fastfetch. Third-party tools are downloaded from their official sources, not bundled.
Theme files, scripts and wallpaper in this repo: MIT © Alrayyan Umar.
