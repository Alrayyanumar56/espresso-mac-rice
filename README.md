# ☕ Espresso: make Windows 11 look like macOS (free, one-click)

**Espresso turns Windows 11 into a polished, macOS-style desktop**: a glass top bar and magnifying dock,
frosted File Explorer, 22 vivid colour themes, 68 hand-made 8K wallpapers, desktop widgets with
synced lyrics, and mac cursors. It's one free app with an **Install** button. No coding, no subscription.

<p align="center">
  <a href="https://github.com/Alrayyanumar56/espresso-mac-rice/releases/latest/download/Espresso.exe"><img alt="Download Espresso for Windows 11" src="https://img.shields.io/badge/%E2%AC%87%EF%B8%8F%20Download-Espresso%20for%20Windows%2011-C8A27A?style=for-the-badge&labelColor=1A120E"></a>
  &nbsp;
  <a href="https://github.com/Alrayyanumar56/espresso-mac-rice/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/Alrayyanumar56/espresso-mac-rice?style=for-the-badge&labelColor=1A120E&color=6F4E37&label=version"></a>
  &nbsp;
  <a href="LICENSE"><img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-A47B55?style=for-the-badge&labelColor=1A120E"></a>
</p>

![Espresso on Windows 11: macOS-style dock and top bar, album card with synced lyrics, 8K wallpaper](assets/screenshots/listening-midnight.jpg)

<table>
<tr>
<td><img src="assets/screenshots/studio-synthwave.jpg" alt="Windows 11 rice with flip clock, CPU and memory gauges, app panels and a lyrics card in the Synthwave theme"></td>
<td><img src="assets/screenshots/gallery-koi.jpg" alt="Gallery layout: photo frame widget, flip clock and a Now Playing pill on an 8K cherry-blossom wallpaper"></td>
<td><img src="assets/screenshots/zen-dusk.jpg" alt="Zen layout: a giant poster clock and karaoke-style synced lyrics on a moonlit wallpaper"></td>
</tr>
<tr align="center"><td><b>Studio</b> · Synthwave</td><td><b>Gallery</b> · Koi</td><td><b>Zen</b> · Dusk</td></tr>
</table>

## Why Espresso

Most "make Windows look like a Mac" guides are a weekend of tools, config files and dead links.
Espresso installs and themes everything for you, keeps it consistent, and lets you change it all
from one app, **Espresso Studio**.

| | |
|---|---|
| 🧭 **macOS-style top bar and dock** | A glass top bar (double-click it to go clear) and a dock that magnifies and bounces. Studio's **Bar & dock** page sets what the bar shows and the dock's position, size, hiding, magnify and music chip |
| 🎨 **32 vivid themes** | Every theme is clearly its own colour; 10 are taken straight from the artwork, and any picture can become a theme in one click. Switching takes about a second |
| 🖼️ **68 hand-made 8K wallpapers you can restyle** | Artwork by 19 independent artists: recolour it into your theme (it follows theme switches), make it a duotone poster, or dim and blur it behind your widgets |
| 🌈 **Generated wallpapers in artwork colours** | 20 styles drawn at any resolution, in your theme's colours or in the palette of any artwork |
| 🧩 **Desktop widgets that look good together** | 34 widget versions, big and small: flip and poster clocks, an analog dial, CPU/RAM/GPU gauges, weather, a calendar, a photo frame and Now Playing |
| 🎵 **Synced lyrics on your desktop** | Floating, stage, karaoke or a Spotify-style card, for Spotify, YouTube Music, Apple Music and anything else in Windows' media controls |
| 🪟 **Frosted File Explorer** | Real blurred glass behind Explorer |
| 🖱️ **Mac cursors and Spotlight** | macOS pointers, Spotlight-style search on **Alt + Space**, spacebar file preview |
| 💻 **Matching apps** | Windows Terminal, PowerShell prompt, VS Code, Flow Launcher and Chrome follow the theme |
| 🌈 **RGB that follows the theme** | Any Windows Dynamic Lighting keyboard or mouse, plus Corsair iCUE |
| ⚡ **Fast startup** | Widgets appear the moment you sign in, no admin needed |

---

## 🚀 Install (about 10 minutes, free)

1. Click **Download Espresso for Windows 11** above.
2. Open `Espresso.exe`. Windows may say *"Windows protected your PC"* because the app is new and
   unsigned: click **More info → Run anyway**.
3. On the **Setup** screen everything recommended is already ticked. Type your first name if you'd
   like a greeting, then press **Install**.
4. Windows asks for permission twice (for Explorer glass and the widgets): click **Yes**.

Espresso sorts your desktop apps into panels by itself. Change anything later in the same app.

**Prefer PowerShell?** Paste this into PowerShell and press Enter ([read the script first](get.ps1)):

```powershell
irm https://raw.githubusercontent.com/Alrayyanumar56/espresso-mac-rice/main/get.ps1 | iex
```

**Already installed?** Download the new `Espresso.exe` and run it: it updates itself and keeps your settings.

---

## 🎨 Themes

![Espresso themes for Windows 11](assets/wallpaper/themes-preview.jpg)

**Single colour:** Espresso, Magma, Saffron, Matcha, Emerald, Lagoon, Ocean, Cobalt, Indigo, Lavender,
Orchid, Sakura, Crimson, Nordic, Graphite.
**Two-tone (a separate accent colour):** Midnight (navy, gold), Koi (teal, orange), Dusk (violet, coral),
Aurora (night blue, green), Sonoma (rose, apricot), Synthwave (purple, hot pink), Electric (dark blue, neon cyan).
**From artwork** (the picture's own colours, with the picture as the wallpaper): Tahoe, Kyoto, Liftoff, Blossom,
Marble, Gravity, Drive, Pixel, Canyon, Ultraviolet.

- **Theme from any picture:** open an artwork and press **Use these colours**. Espresso reads the picture's surface and
  accent colours and builds a theme for the bar, dock, widgets and apps.

- **Create theme:** pick a colour, an intensity, a second colour and a wallpaper, with a live preview.
- **Day & night:** one theme by day, another by night, switched by the clock.
- Themes from older versions switch to their closest new theme by themselves.

## 🖼️ Wallpapers

Three tabs in Studio: **Artwork**, **Generated** and **Your pictures**.

![Espresso Studio: restyle an 8K artwork with theme colours, dim, blur and vignette, or turn it into a theme](assets/screenshots/studio-artwork.jpg)

- **Artwork:** 68 hand-made wallpapers in true 8K by independent artists, credited under each one. Open one to style it:
  - **Colours:** *Original*, *Theme colours* (re-hued into your theme while keeping the picture's shading, and
    re-coloured by itself when you switch themes), *Duotone* (a two-tone poster in your theme's colours) or *Mono*.
  - **Dim**, **Blur**, **Saturation** and **Vignette**, with a live preview, so widgets stay readable on any picture.
  - **Use these colours:** turn the picture's palette into a theme.

  A picture downloads the first time you use it and is fitted to your screen exactly.
- **Generated:** 20 crisp styles (Dunes, Tide, Hills, Peaks, Sea, Pines, Skyline, Synth, Mosaic, Seventies, Bauhaus,
  Prism, Orbit, Horizon, Galaxy, Luna, Neon, Contour, Soundwave, Aurora). **Colours from** paints them in your theme's
  colours or in any artwork's palette. **Save an 8K copy** renders 7680 × 4320; **Change by itself** rotates hourly or daily.
- **Your pictures:** add any image.

## 🧩 Layouts and widgets

Pick one of **9 layouts**, each a different kind of desk, then change any widget.

| Layout | What's on it |
|---|---|
| **Espresso** | Classic clock and app panels on the left, stats and floating lyrics on the right |
| **Listening** | A big album card with controls, its lyrics beside it |
| **Gallery** | A big photo frame, a flip clock beneath, the song in a pill |
| **Zen** | A giant poster clock and one karaoke line |
| **Studio** | Flip clock, big gauges, labelled apps and a lyrics card |
| **Observatory** | Analog dial, live graph, big weather and this week |
| **Planner** | Calendar page, this month, weather and apps |
| **Cinema** | Lyrics on stage, the song in a pill |
| **Terminal** | Digital clock, big numbers, a polaroid photo and a karaoke line |

**Widgets:** Clock (Classic, Hero, Poster, Flip, Dial, Digital, Stack, Calendar, Words, Line) ·
System (Gauges, Strip, Rings, Graph, Numbers, Text) · Now Playing (Album, Mini) ·
Lyrics (Floating, Stage, Card, Karaoke, Side) · Photo frame (Frame, Portrait, Polaroid) ·
Weather (Big, Card, Glance) · Calendar (Month, Week) · App panels (Compact, Labelled, Row).
Save your own layouts, and export or import them.

## 🪟 Two desktop styles and the Dashboard

- **Mac** (the default): a glass top bar and a magnifying dock.
- **Shell**: a soft frame runs round every screen with rounded inner corners, and panels slide out of the frame itself.
  Light, dark, or matching your wallpaper. Pick it at the top of Studio's first page (Desktop look).
  - **Sidebar** (left edge): workspaces (Windows' virtual desktops: click to switch, scroll, **+** for a new one),
    the dashboard tabs, your open apps, the app in front, and one-click icons for the network, Bluetooth,
    eye comfort (night light), volume (scroll to change, right-click to mute) and background apps, then the clock and power.
  - **Rest the mouse on the top edge**: the Dashboard slides down. Move away and it goes back.
  - **Rest the mouse on the right edge**: tall volume and screen-brightness sliders, Lock / Sign out / Sleep /
    Restart / Shut down, notifications, and a **Background** tab listing the apps running behind tray icons,
    each with a Quit button. Changing the volume with your keys shows the sliders for a moment.

**The Dashboard** opens from the top bar's clock, the sidebar, or **Ctrl+Alt+D**:
- **Home:** weather, you and your PC, a big clock, this month, CPU / memory / disk, and the music player with a little cat that bops along.
- **Media:** the song with a seek bar, a ring that moves with the real volume, and synced lyrics.
- **System:** live CPU and memory graphs, your drives, and Studio / Task Manager / Settings / Lock / Sleep / Restart / Shut down.

It uses almost no CPU while it's closed.

## 🎵 Now Playing and synced lyrics

Follows your music players only: Spotify, and YouTube Music (its app, or music.youtube.com in a browser).
YouTube videos, voice notes and other sounds are ignored.

- **Dock chip:** hover to seek, skip and pause; click to bring the player forward.
- **Now Playing widget:** cover art, song and artist, previous/play/next, and a progress bar you can click to jump to any point. Click the cover or title to open the player. Comes as a big card or a slim pill.
- **Lyrics:** every line keeps the same size, so nothing jumps or re-wraps as the song moves on.
  Espresso picks the timing most versions of a song agree on.
- **Out of sync?** Scroll on the lyrics: up if the words come late, down if early (0.25 s a notch).
  The fix is remembered for that song.
- Lyrics come from [LRCLIB](https://lrclib.net) (free, no account). Only the song's title, artist, album and length are sent.

## 🌈 Keyboard and mouse lighting

Espresso **never writes to your device's memory**.
- **Windows Dynamic Lighting devices** (many Razer, Logitech G, ASUS, HyperX, SteelSeries, Microsoft and newer Corsair):
  set to follow the theme's accent colour.
- **Corsair iCUE:** a slowly drifting gradient in your theme's colours (needs iCUE open).
- **Other brands:** set the colour in the brand's own app.

---

## ❓ FAQ

**How do I make Windows 11 look like a Mac?**
Install Espresso and press **Install**: it sets up the top bar, dock, cursors, glass Explorer, theme and widgets in one go.

**Is it free? Is it safe?**
Yes, free and open source (MIT). Third-party tools (Seelen UI, Rainmeter, Flow Launcher, ExplorerBlurMica) are downloaded
from their official sources. Everything can be undone (see below).

**Does it slow my PC down?**
The widgets use Rainmeter, which is light. Setup can also turn off Windows ads, tips and background game recording.

**Do I need Claude or any AI?**
No. Espresso is a normal app. If you use [Claude Code](https://claude.com/claude-code), it can also apply and tailor the
setup as a skill:
`git clone https://github.com/Alrayyanumar56/espresso-mac-rice "$HOME\.claude\skills\espresso-mac-rice"`, then `claude "apply the espresso mac rice"`.

**Widgets took long to appear after a restart?**
Since 2.4 they start the moment you sign in. Open Espresso once after updating, and it moves them to the fast start by itself.

## ↩️ Undo anything

| To undo | Do this |
|---|---|
| Colours, cursors, wallpaper | Double-click the `.reg` files in `Documents\espresso-backup` (saved the first time Setup runs and never overwritten, so they hold your own Windows settings) |
| Explorer glass | Run `uninstall.cmd` in `%LOCALAPPDATA%\ExplorerBlurMica` |
| Startup | Task Scheduler → delete **Espresso Startup** |
| Desktop icons | Right-click the desktop → View → Show desktop icons |
| Dock and top bar | Quit **Seelen UI** from its tray icon |

## 🛠️ Common problems

- **Close/minimise buttons slide under the top bar:** happens after Explorer restarts. Re-run **Top bar & dock** in Setup.
- **Widgets don't appear:** make sure Rainmeter is running (Start → Rainmeter), or re-run **Desktop widgets** in Setup.
- **Dock doesn't come back over a full-screen app:** push the mouse to the very bottom edge and hold.
- **"Windows protected your PC":** the app is unsigned; use **More info → Run anyway**, or the PowerShell install.

## Credits and licences

**Wallpaper artwork** (Wallpaperz free pack). All rights stay with the artists; each is credited in Studio
under their work. Are you one of them and want a different credit or your work removed? [Open an issue](https://github.com/Alrayyanumar56/espresso-mac-rice/issues).

<details><summary>Artists and their wallpapers</summary>

| Artist | Wallpapers |
|---|---|
| **Ali Veysi** | Earth Emblems, Moonlight Moments |
| **Alisher Isagaliev** | Serene Sceneries |
| **Arif Afifudin** | Fauna Fields, Hilly Highlands, Jolly Java, Layered Lines, Lightless Lines, Luminous Lines, Wavy Weaves |
| **Artifex** | Glow Grid, Grainy Gradient, Moody Mountains, Silent Sanctuary |
| **Atif Shakeel** | Fabulous Forest |
| **BOLD** | Ethereal Eclipse |
| **Chathum Navanjana** | Abstract Arrangements |
| **Cheez** | Anime Auras, Haunted Horizons, Mighty Motifs, Monochrome Milieux, Punk Personas |
| **Edubagas** | Peaceful Paths |
| **Hanane Nasser** | Furry Flows, Twisting Tides |
| **Hanin** | Halo Hyperwaves, Resonant Radiance |
| **Hosein Mansouri** | Breezy Birds, Visual Vibration |
| **Lu6y** | Marble Maze, Pixel Pictures, Serene Sakura |
| **Mahim** | Tahoe Twilight |
| **Michael Swengel** | Glossy Gravity, Oval Oscillations |
| **SplashyLocket** | Cottage Cats, Falling Foliage, Global Glimpses, Honeycomb Hues, Mystic Motifs, Nature Nights, Pumpkin Prowls, School Sketches, Stellar Sojourn |
| **Vectorystore** | Autumn Advent, Coastal Cities, Eternal Earthscapes (1–10), Nature Nirvana |
| **WallMedia** | Gleaming Glass, Topographic Threads |
| **WallRod** | Autumnal Abodes, Botanic Biomes, Cosmic Comics, Fleeting Fauna, Fluffy Fields, Harvest Horizons, Lovely Lanes, Seaside Sanctuary, Vivid Ventures |

</details>

**Tools:** Seelen UI · ExplorerBlurMica (LGPL-3.0, Maplespe) · apple_cursor (GPL-3.0, ful1e5) ·
Flow Launcher (MIT; the Espresso theme is derived from its "Darker" theme) · Rainmeter (GPL-2.0) · Corsair iCUE SDK ·
lyrics by LRCLIB · weather by wttr.in · Windows media API via PyWinRT · Oh My Posh · fastfetch.
Third-party tools are downloaded from their official sources, not bundled.

Theme files, scripts, generated wallpapers and the app: MIT © Alrayyan Umar. If Espresso made your desktop nicer,
a ⭐ helps other people find it.

<sub>Keywords: macOS theme for Windows 11 · Windows 11 rice · make Windows look like Mac · Rainmeter widgets · synced lyrics desktop widget ·
Seelen UI theme · liquid glass Windows · macOS dock for Windows · Windows desktop customization · 8K wallpapers</sub>
