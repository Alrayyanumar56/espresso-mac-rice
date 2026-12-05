# ☕ Espresso Mac Rice for Windows 11

Created by **Alrayyan Umar**, built with Claude Code.

Make Windows 11 look like a polished MacBook with frosted "liquid glass" and 11 colour themes.
**One free app, one Install button.** No coding, no AI subscription needed.

<p align="center">
  <a href="https://github.com/Alrayyanumar56/espresso-mac-rice/releases/latest/download/Espresso.exe"><img alt="Download Espresso" src="https://img.shields.io/badge/%E2%AC%87%EF%B8%8F%20Download-Espresso%20for%20Windows-C8A27A?style=for-the-badge&labelColor=1A120E"></a>
  &nbsp;
  <a href="#-one-line-install"><img alt="One-line install" src="https://img.shields.io/badge/%E2%9A%A1%20One--line-install-A47B55?style=for-the-badge&labelColor=1A120E"></a>
  &nbsp;
  <a href="#-optional-let-claude-tailor-it"><img alt="Claude skill" src="https://img.shields.io/badge/%F0%9F%A4%96%20Optional-Claude%20skill-6F4E37?style=for-the-badge&labelColor=1A120E"></a>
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
| 🌈 **Keyboard & mouse lighting** | RGB devices follow the theme: any Dynamic Lighting device, plus Corsair iCUE |
| 🎵 **Now Playing & lyrics** | Hover or tap the dock's music chip to seek, skip and pause; synced lyrics on the desktop |
| 🔁 **Starts with Windows** | Widgets, launcher and helpers come back by themselves after a restart (no admin needed) |
| ⚡ **Speed-up (optional)** | Turns off junk that slows startup, with an undo |

---

## 🚀 Install (about 10 minutes, free)

1. Click **Download Espresso for Windows** above.
2. Open `Espresso.exe`. Windows may say *"Windows protected your PC"* because the app is new and
   unsigned: click **More info → Run anyway**.
3. The **Setup** screen opens. Everything recommended is already ticked. Type your first name if
   you'd like a greeting on your desktop, then press **Install**.
4. Windows asks for permission twice (for Explorer glass and the desktop widgets): click **Yes**.
   Can't see the prompt? Press **Alt + Tab**.

That's it. Espresso sorts your desktop apps into panels by itself, and you can change everything
later in the same app.

### ⚡ One-line install
Prefer PowerShell? Open **PowerShell** (Start → type `PowerShell` → Enter), paste this, press Enter:

```powershell
irm https://raw.githubusercontent.com/Alrayyanumar56/espresso-mac-rice/main/get.ps1 | iex
```

It downloads the same app and opens it ([read the script](get.ps1)).

### 🤖 Optional: let Claude tailor it
If you use [Claude Code](https://claude.com/claude-code) (paid Claude plan), Claude can do the
setup for you and adapt it to your PC: smarter app sorting, fixing problems as it goes, custom tweaks.

```powershell
git clone https://github.com/Alrayyanumar56/espresso-mac-rice "$HOME\.claude\skills\espresso-mac-rice"
claude "apply the espresso mac rice"
```

Or the all-in-one version that also installs Git and Claude Code:
`irm https://raw.githubusercontent.com/Alrayyanumar56/espresso-mac-rice/main/install.ps1 | iex`

---

## 🎨 Espresso Studio: change things without typing

Open **Espresso** from the Start menu (or press **Alt + Space** and type `espresso`). It has four tabs:
**Setup** (install or repair any part), **Themes**, **Wallpapers** and **Desktop**.

- **Themes:** click a theme; everything recolours in about 20 seconds.
- **Wallpapers:** pick Waves, Aurora or Minimal for your theme, or **Add a picture** of your own.
- **Desktop:** the app panels on your desktop.
  - **＋ Add** on a panel → search your installed apps, or paste the path of any `.exe`
    (handy for games).
  - Drag apps between panels, click a name to rename, **✕** to remove.
  - **＋ New panel** for another group, then **Save & rebuild panels**.

Prefer typing? `theme midnight` in PowerShell.
Make your own theme by adding a line to `themes/themes.json` with a `hue` (0-360) and a
`sat` (colour strength), then pick it in the Studio.

---

## 🫧 Clear top bar
Double-click an empty spot on the top bar to fade its glass away (text floats on your wallpaper).
Double-click again to bring the glass back. It remembers your choice, even across theme switches.
Included in Setup (**Double-click clear top bar**).

---

## 🧩 Layouts & widgets

Espresso Studio has a **Layouts** page and a **Widgets** page.

- **Widget versions:** Clock (Classic, Hero, Stack, Line, Dial, Digital, Calendar, Words), System (Strip, Rings, Text, Graph, Numbers), Lyrics (Floating, Stage, Card, Karaoke, Side), App panels (Compact, Labelled, Row) and **Weather** (Glance, Card). Each can also be hidden.
- **21 layouts** combine versions and arrange them on screen: **Espresso**, **Zen**, **Studio**, **Cinema**, **Night Owl**, **Gallery**, **Dashboard**, **Concert**, **Minimal**, **Observatory**, **Morning**, **Terminal**, **Weekend**, **Radio**, **Focus**, **Workbench**, **Lounge**, **Retro**, **Breeze**, **Command** and **Poet**.
- **Make your own:** change any widget, then **Save as layout**. **Export** your layouts to a file and **Import** a friend's.
- **Weather** comes from [wttr.in](https://wttr.in) (no account; it finds your city from your connection) and refreshes every 20 minutes.

## 🖼️ Wallpapers & themes

- **36 original wallpaper styles**, generated in your theme's colours at any resolution. **Save an 8K copy** renders 7680×4320.
  - Scenes: Hills, Peaks, Pines, Dunes, Horizon, Moonlit, Skyline, Luna, Orbit, Aurora, Clouds, Retro, Ripple
  - Abstract: Tide, Marble, Smoke, Orb, Silk, Ribbons, Mesh, Glass, Bloom, Nebula, Galaxy, Lava, Neon
  - Graphic: Bauhaus, Halftone, Prism, Contour, Flow, Soundwave, Rain, Paper, Mosaic, Seventies
- **Change by itself:** a new wallpaper every hour or every day (Wallpapers page).
- **53 themes**, each paired with a wallpaper, with filters (Warm, Nature, Cool, Violet, Neutral), search and **Surprise me**.
  Espresso, Matcha, Midnight, Rosé, Lavender, Graphite, Ocean, Ember, Crimson, Forest, Frost, Sakura, Dusk, Borealis, Sahara, Nordic, Cosmos, Velvet, Citrus, Lagoon, Peony, Obsidian, Neon, Sage, Amber, Sonoma, Glacier, Mocha, Cherry, Mint, Coral, Plum, Tokyo, Polar, Indigo, Jade, Saffron, Slate, Rust, Orchid, Teal, Mauve, Cobalt, Olive, Moonstone, Lo-fi, Synthwave, Magma, Cathedral, Groovy, Nimbus, Koi and Electric.
- **Create theme:** pick a main colour, intensity, a second colour and a wallpaper, with a live preview. Your themes can be edited or deleted later.
- **Day & night:** switch to one theme in the morning and another in the evening, by the clock.
- Switching themes takes about a second.

## 🎵 Now Playing & lyrics

Included in Setup (tick **Now Playing & lyrics**). Works with anything that shows in Windows' media controls: Spotify, YouTube in a browser, Apple Music and more.

- **Hover the music chip in the dock:** a small glass card (blurred album art behind it) with a seek bar you can click or drag, and previous / play-pause / next.
- **Click or tap the chip, or the card's art/title:** the app that's playing (Spotify, your browser...) comes to the front.
- **Lyrics on the desktop**, in two styles (Espresso Studio → **Widgets**):
  - **Floating** (default): no background; the current line sits big in the middle and pops in, with lines above and below fading out at the edges.
  - **Card**: Spotify's lyrics view, a card coloured from the album art.
  Showing the song and artist is optional.
  Lyrics come from [LRCLIB](https://lrclib.net) (free, no account). Only the song's title, artist, album and length are sent.

## 🌈 Keyboard & mouse lighting

Included in Setup (tick **Keyboard & mouse lighting**). It works out what you have by itself, and **never writes to your device's memory**.

- **Any brand with Windows Dynamic Lighting** (many Razer, Logitech G, ASUS, HyperX, SteelSeries, Microsoft and newer Corsair devices):
  turned on and set to follow the Windows accent colour, so your lights change with every theme. Check yours in
  **Settings → Personalization → Dynamic Lighting**.
- **Corsair (iCUE):** a slowly drifting gradient in your theme's colours that starts with Windows. Needs iCUE open.
- **Everything else** (for example Redragon): set the colour in that brand's own app. Suggested: **R 255 · G 150 · B 60** (warm latte).
  An older Redragon M601 feature was removed after it scrambled a mouse's button settings;
  if that happened to you, open Redragon's app → **Restore defaults** → **Apply** (for both modes), or restart your PC.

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

- **Widgets or launcher missing after a restart:** open Espresso once (it repairs startup by itself), or run Setup → **Start with Windows**.
- **Close/minimize buttons slide under the top bar:** this happens after Explorer restarts.
  Quit and reopen Seelen UI (or re-run **Top bar & dock** in Espresso's Setup tab).
- **Widgets don't appear:** make sure Rainmeter is running (Start → Rainmeter).
- **Dock doesn't come back over a full-screen app:** push the mouse to the very bottom edge and hold.
- **"Windows protected your PC" on the .exe:** it's unsigned; use **More info → Run anyway**,
  or use the one-line install instead.

## Credits & licences
Seelen UI · ExplorerBlurMica (LGPL-3.0, Maplespe) · apple_cursor (GPL-3.0, ful1e5) ·
Flow Launcher (MIT; Espresso theme derived from its "Darker" theme) · Rainmeter (GPL-2.0) ·
Corsair iCUE SDK (`cuesdk`) · lyrics by LRCLIB · Windows media API via PyWinRT · Redragon M601 protocol from so1der/m601 (GPL-3.0) ·
Oh My Posh · fastfetch. Third-party tools are downloaded from their official sources, not bundled.
Theme files, scripts and wallpaper in this repo: MIT © Alrayyan Umar.
