# ☕ Espresso Mac Rice for Windows 11

Created by **Alrayyan Umar**, built with Claude Code.

Make Windows 11 look like a polished MacBook with warm coffee colours and frosted
"liquid glass", and let **Claude do all the work for you**.

![Espresso desktop](assets/wallpaper/coffee-waves.jpg)

## What you get

| | |
|---|---|
| 🧭 **Mac-style top bar + dock** | Frosted dock that magnifies and bounces like macOS, hides when an app is full-screen |
| 🪟 **Frosted File Explorer** | Real blurred glass behind Explorer |
| 🎨 **Coffee colours everywhere** | Dark mode, latte accent, custom wave wallpaper + lock screen |
| 🖱️ **Mac cursors & shortcuts** | macOS pointers, Spotlight search on **Alt + Space**, spacebar file preview |
| 🧩 **Clean desktop with widgets** | Big clock, system stats, and glass panels holding *all* your apps (nothing gets lost) |
| 💻 **Matching apps** | Windows Terminal, PowerShell, VS Code, Chrome themes |
| 🎭 **6 themes, one click** | Espresso, Matcha, Midnight, Rosé, Lavender, Graphite: switch everything at once |
| 🌈 **RGB sync (optional)** | Corsair keyboards glow in a slowly moving coffee gradient |
| ⚡ **Speed-up (optional)** | Turns off junk that slows startup, with an undo |

---

## 🚀 Install it (beginner friendly, about 15 minutes)

### Step 1: Get Claude Code
Claude Code is the AI assistant that does the setup for you.
Install it from **https://claude.com/claude-code** and sign in.

### Step 2: Get the skill
A *skill* is a recipe Claude can follow. Open **PowerShell** (press Start, type
`PowerShell`, press Enter), paste this line and press Enter:

```powershell
git clone https://github.com/Alrayyanumar56/espresso-mac-rice "$HOME\.claude\skills\espresso-mac-rice"
```

> **"git is not recognized"?** Install Git first: paste `winget install Git.Git`, press Enter,
> close and reopen PowerShell, then run the line above again.
>
> **Don't want Git?** Click the green **Code** button on this page → **Download ZIP**, unzip it,
> rename the folder to `espresso-mac-rice` and move it into `C:\Users\<you>\.claude\skills\`.

### Step 3: Ask Claude
In PowerShell type `claude`, press Enter, and say:

```
apply the espresso mac rice
```

That's it. Claude installs the apps, applies the theme, builds your desktop panels from
*your own* apps, and checks its work with screenshots.

### Step 4: Click "Yes" a few times
A few parts need Windows administrator permission, which Claude isn't allowed to grant
itself. Claude tells you exactly when. You just:
- double-click the file Claude names, or
- click **Yes** on the blue Windows "User Account Control" pop-up.

> **Can't see the pop-up?** The new dock replaces the old taskbar, where it normally flashes.
> Press **Alt + Tab** and pick **User Account Control**.

---

## 🎨 Themes: switch the whole look in one go

![All themes](assets/wallpaper/themes-preview.jpg)

Six themes ship with it: ☕ **Espresso**, 🍵 **Matcha**, 🌙 **Midnight**, 🌸 **Rosé**,
💜 **Lavender**, 🩶 **Graphite**. Switching recolours *everything* at once: dock and top
bar, Windows accent, wallpaper and lock screen, desktop widgets, Terminal, VS Code,
Flow Launcher, Explorer glass and your RGB keyboard.

**Three ways to switch:**
1. Press **Alt + Space**, type `theme`, pick one.
2. In PowerShell: `theme matcha` (or `theme` alone to list them).
3. Ask Claude: *"switch to the midnight theme"*.

Want your own? Add a line to `themes/themes.json` with a `hue` (0-360) and a `sat`
(saturation multiplier), then run `theme <yourname>`.

---

## 🌈 RGB sync (Corsair iCUE)

Ask Claude **"set up the espresso RGB sync"**, or do it yourself:

```powershell
powershell -ExecutionPolicy Bypass -File "$HOME\.claude\skills\espresso-mac-rice\scripts\install-rgb.ps1"
```

- Needs **iCUE** open. Your Corsair devices get a slowly drifting
  roast → caramel → latte → cream gradient, and it starts with Windows.
- Prefer it still? Add `-Static` at the end of the command.
- **Other brands** (Redragon, Razer, Logitech…): open that brand's app and set a
  static colour of **R 255 · G 150 · B 60** (warm latte), or a breathing effect
  between **R 110 G 38 B 6** and **R 255 G 214 B 150**.
- Turn it off: Task Manager → Startup apps → disable **EspressoRGB**.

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

## ❓ Common problems

- **Close/minimize buttons slide under the top bar:** this happens after Explorer restarts.
  Ask Claude to "fix the top bar" (it restarts Seelen UI), or quit and reopen Seelen UI yourself.
- **Widgets don't appear:** make sure Rainmeter is running (Start → Rainmeter).
- **Dock doesn't come back over a full-screen app:** push the mouse all the way to the bottom
  edge of the screen and hold it there for a moment.

## Requirements
Windows 11, Claude Code and an internet connection. Claude installs everything else
(Python, apps via winget) as needed.

## Credits & licences
Seelen UI · ExplorerBlurMica (LGPL-3.0, Maplespe) · apple_cursor (GPL-3.0, ful1e5) ·
Flow Launcher (MIT; Espresso theme derived from its "Darker" theme) · Rainmeter (GPL-2.0) ·
Corsair iCUE SDK (`cuesdk`) · Oh My Posh · fastfetch. Third-party tools are downloaded from
their official sources, not bundled.
Theme files, scripts and wallpaper in this repo: MIT © Alrayyan Umar.
