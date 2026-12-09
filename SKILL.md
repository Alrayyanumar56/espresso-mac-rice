---
name: espresso-mac-rice
description: Turn a Windows 11 PC into a polished macOS-style desktop with coffee/espresso accents and liquid-glass UI — Seelen UI top bar + magnifying dock, frosted Explorer, latte accent, mac cursors, Spotlight-style launcher, themed Terminal/VS Code/Chrome, desktop app shelves + clock widgets, and a safe startup clean-up. Use when the user asks for the "espresso", "coffee mac", "mac look on Windows" rice, or to reapply/repair it.
---

# Espresso Mac Rice (Windows 11)

Coffee premium accents + macOS feel + liquid glass. Everything is reversible and
per-user unless noted. Read the whole file before starting; the **Gotchas** section
is the difference between "amazing" and "glitchy".

## Palette
espresso `#1A120E` · deep `#120C09` · roast `#4E3424` · coffee `#6F4E37` ·
caramel `#A47B55` · **latte accent `#C8A27A`** · cream `#EADBC8`

## Ground rules
- Work in this order, check each step by screenshot (DPI-aware capture, see below), **once**.
  Do not loop re-verifying something that already works; users find that annoying.
- Anything needing admin (UAC) is **handed to the user** as a file to double-click/run as admin.
  Don't try to self-elevate or work around a refused elevation.
- Ask before: changing startup apps they may rely on, hiding desktop icons, publishing anything.
- Back up before overwriting (scripts here do: `*.espresso-bak`, `Documents\espresso-backup`).
- Keep title bars neutral. Coloured title bars read as "old Windows".

## Steps

### 0. Detect the machine
`winget --version`, Python 3 + Pillow/numpy (`pip install pillow numpy`), primary resolution
and per-monitor DPI (secondary monitors are often 96 dpi vs 120/144 on the main one), and
whether the shell is elevated (usually not).

### 1. Wallpaper + colours + lock screen
- `python -I assets/wallpaper/wall.py "%USERPROFILE%\Pictures\Wallpapers\coffee-waves.jpg"`
  (edit `W, H` in wall.py to the primary resolution; a 2560×1440 copy ships in assets).
- `powershell -File scripts/apply-colors.ps1` → dark mode, latte accent palette, neutral title
  bars, wallpaper, lock screen. Restart Explorer afterwards (`Stop-Process -Name explorer`).

### 2. Apps (one winget call each, `--scope user` where possible)
`Seelen.SeelenUI`, `Flow-Launcher.Flow-Launcher`, `QL-Win.QuickLook`, `JanDeDobbeleer.OhMyPosh`,
`Fastfetch-cli.Fastfetch`. Font: `oh-my-posh font install JetBrainsMono` (the winget Nerd Font
package has no user-scope installer). Run installs in the background.

### 3. Cursors
`powershell -File scripts/install-cursors.ps1`

### 4. Seelen UI (top bar + dock)
Launch Seelen once (so `%APPDATA%\com.seelen.seelen-ui` exists), then
`powershell -File scripts/install-seelen-theme.ps1`. Settings shipped:
window manager off (no tiling surprises), wallpaper manager off (it overrides the wallpaper),
top bar `hideMode: Never` (reserves space so maximised windows' caption buttons aren't
covered), dock `hideMode: Always` (mac auto-hide: the dock shows only while the cursor rests on the
bottom edge). Not `OnOverlap`: Seelen often misses window changes and leaves the dock stuck
showing over maximised windows.

### 5. Terminal, shell, VS Code, Flow Launcher
`python -I scripts/merge_configs.py all` — merges, never wipes. Flow needs one prior launch
so its Settings.json exists. Hotkey becomes Alt+Space.

### 6. Explorer liquid glass (admin, user runs it)
Download the latest `Release_x64.zip` from github.com/Maplespe/ExplorerBlurMica, extract to
`%LOCALAPPDATA%\ExplorerBlurMica`, copy `assets/explorer/config.ini` over theirs (acrylic,
espresso tint `a=105`), then have the **user** run `register.cmd` (UAC). Undo = `uninstall.cmd`.
Verify registration with `reg query HKLM\SOFTWARE\Classes\CLSID /s /f ExplorerBlurMica /d`
(fast) — never enumerate HKCR\CLSID in PowerShell (it hangs for minutes).

### 7. Chrome (user loads it)
`assets/chrome` is an unpacked theme: chrome://extensions → Developer mode → Load unpacked.

### 8. Desktop shelves + clock (Rainmeter)
Rainmeter's installer is machine-wide; the user runs it (rainmeter.net or GitHub release).
Before or after install:
1. `powershell -File scripts/extract-icons.ps1` → icons + `name|path|icon` lines.
2. You (Claude) categorise those into groups (Games / Apps / Dev & Tools …), friendly labels,
   write `shelves.json` (`{"name": "<first name or empty>", "screen_width": W, "groups": [...]}`).
3. `python -I scripts/gen_rainmeter.py shelves.json` (add `--force-ini` only if the user has no
   Rainmeter layout to keep). Low-res icons (e.g. tiny 32 px ones) look bad; normalise/trim
   with Pillow or draw a simple replacement.
4. Only after the shelves render: offer to hide desktop icons (right-click desktop → View →
   Show desktop icons toggles it back). Never move or delete the user's shortcuts — the
   shelves launch them in place. Users want apps visible, not buried in folders.

### 9. Optional
- Wallpaper Engine: Open from File → `assets/wallpaper-engine/index.html` (animated waves, 30 fps cap).
- **Mac window animations:** Windows has no setting for open/close/minimize animations. Optional:
  Windhawk (windhawk.net, admin install by the user) + its "macOS Minimize Animation" mod, installed
  from inside Windhawk's UI. Warn about anti-cheat (Riot Vanguard etc.) with process-injection tools.
- Startup clean-up (step below).

### 9a. Now Playing & lyrics
`Espresso.exe --media` (scripts/media.py): Windows media session API (pywinrt) for state/seek/skip; UI Automation finds Seelen's dock media chip (wide Button with a Text inside a 'Dock/Taskbar' window; WindowFromPoint is useless there because the dock is click-through); a pywebview popup opens on hover (350 ms) or click/tap. Lyrics: lrclib.net -> Rainmeter `Espresso\Lyrics` via WM_COPYDATA bangs (never launches Rainmeter). Enabled by ~/.config/espresso/media.on + Run key EspressoMedia.

### 9b. RGB sync (optional, ask first)
Corsair: `powershell -File scripts/install-rgb.ps1` (add `-Static` for no drift). Uses the official
iCUE SDK (`pip install --user cuesdk`); colours only show while the background pythonw process stays
connected, so it runs at login via `HKCU\...\Run\EspressoRGB`. The bindings crash on `disconnect()`
and if the state callback is a lambda (GC'd) — the script avoids both. Run user-site Python
**without** `-I` or `cuesdk` isn't importable. Any brand that supports Windows 11 Dynamic Lighting: `theme.enable_dynamic_lighting()` (HKCU\Software\Microsoft\Lighting, UseSystemAccentColor=1) makes it follow the accent; live control only. Helpers must be started with `theme.spawn()` (strips PyInstaller env) or they die when the app window closes. Other brands (e.g. Redragon M601 via its own
OemDrv app) have no SDK: tell the user the colour to set (R255 G150 B60, or breathing
R110 G38 B6 ↔ R255 G214 B150).

### 10. Optimise (ask first)
- Big win = startup apps. Disable via
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run`, value
  `03 00 00 00` + 8-byte FILETIME (exactly what Task Manager writes, user can re-enable there).
  Good candidates: Edge/Chrome auto-launch, Docker Desktop, Riot/Epic launchers, uTorrent Web.
  Keep what they use daily (Discord, Steam, RGB/fan software, VPN, cloud sync).
- User-level: ContentDeliveryManager suggestions off, advertising ID off, Start recommendations
  off, GameDVR background capture off. Don't disable background apps globally (breaks Store-app
  notifications such as WhatsApp).
- Services need admin: hand over `assets/optimize/optimize-services-ADMIN.cmd`
  (DiagTrack, dmwappushservice, MapsBroker, RetailDemo, AMD AUEP startup) + the UNDO script.
  Leave SysMain/WSearch alone.

### 11. Themes
`scripts/theme.py <name>` (or `theme <name>` in PowerShell, or Start-menu "Theme - X" via
Alt+Space after `theme.py install-shortcuts`) re-tints every coffee-family colour from the
coffee master assets to the theme hue (themes/themes.json: hue, sat, vivid, ahue; written by
scripts/build_themes.py), keeping lightness, and
re-applies: Seelen CSS (+restart), accent registry, wallpaper (rendered + cached per theme) and
lock screen, Terminal scheme, prompt/fastfetch, VS Code, Flow theme, ExplorerBlurMica tint,
Rainmeter skins (regenerated from ~/.config/espresso/shelves.json, then recoloured), RGB script,
and a Chrome theme folder (manual load). ANSI colour keys are never shifted. Always edit the
coffee assets, never the live files: the next switch overwrites live copies.
- **Themes must look different, not just be different numbers.** The coffee palette is only ~40 %
  saturated, so `sat` alone gives dusty colours: `vivid` lifts mid-tones (accents) to real
  saturation, and `ahue` gives accents their own hue (dark shades take `hue`, light/mid take
  `ahue`, as a clean switch: a blended hue passes through muddy in-between colours). Keep themes
  ≥ ~25° apart or give them a different accent; check with a swatch sheet before shipping.
  Removed themes map to successors in `_aliases` (theme.resolve) so schedules/shortcuts keep working.
- PowerShell's `$PROFILE` lives in the *real* Documents folder (often OneDrive) — never assume
  `%USERPROFILE%\Documents`.

### 12. Espresso Studio + easy install
- `scripts/studio.py` (packaged as `Espresso Studio.exe`, PyInstaller --onefile --windowed, icon
  assets/studio.ico): local 127.0.0.1 server + Edge `--app` window. Tabs: Themes (theme.apply),
  Wallpapers (styles waves/aurora/minimal via `theme.render_wallpaper`, or custom pictures stored in
  Pictures\Wallpapers\custom, remembered as `custom:<path>` so theme switches keep them), Desktop
  (edits ~/.config/espresso/shelves.json, extracts icons with scripts/icon-for.ps1, rebuilds
  Rainmeter in the current theme). The exe loads theme.py from the skill folder at runtime, and
  theme.py uses the system `python` for subprocesses when frozen.
- `install.ps1` (repo root) = one-line installer: Git (winget) → clone/pull skill → Claude Code via the
  official `irm https://claude.ai/install.ps1 | iex` → `claude "apply the espresso mac rice"`.
  `EspressoSetup.exe` (scripts/setup_launcher.py) just runs it in a PowerShell window.
- Redragon M601-RGB (258A:1007): `assets/rgb/redragon_m601.py` (hidapi). Windows splits the device:
  report 5 (6-byte commands) and report 4 (520-byte data) live on *different* HID collections, so
  pick paths by HidP_GetCaps FeatureReportByteLength. Windows returns 123 bytes; pad to 520.
  Only bytes 53 (effect, 6 = Colorful Steady), 57-59 (steady colour) and 86-100 (5 LED colours)
  change; button blocks are written back as read. Backup + `--restore` included. GPL-3.0 file.

### 13. Double-click clear top bar (Omarchy-style)
`scripts/install-topbar-toggle.ps1` installs `assets/topbar/topbar_toggle.py` (pythonw, HKCU Run
"EspressoTopbar"): a WH_MOUSE_LL hook that detects a double-click inside each monitor's reserved
top strip (rcWork.top − rcMonitor.top) and adds/removes `assets/seelen/theme/topbar-clear.css`
in the live toolbar.css. **Seelen hot-reloads theme CSS** (no restart), and the glass lives on
`.ft-bar::before` with an opacity transition, so it fades. State: ~/.config/espresso/topbar-mode;
theme.py re-applies clear mode after switches. Keep the hook callback tiny (file work in a thread).

### 14. The standalone app (preferred for non-Claude users)
`Espresso.exe` = `scripts/studio.py` built with PyInstaller (--onefile --windowed, bundles assets/scripts/themes
under `espresso/`, plus webview, pythonnet, cuesdk, hidapi, numpy, Pillow). On launch it unpacks the bundle to
`%LOCALAPPDATA%\Espresso\app` (re-unpacked when APP_VERSION changes) and loads theme.py from there
(**register it in sys.modules["theme"]** or setup_steps can't find it). Native window via pywebview (edgechromium).
Modes: `--rgb`, `--topbar` (background helpers run from the exe, no Python needed), `--theme <name>`.
Setup tab = `scripts/setup_steps.py` (idempotent steps; admin ones use winget/ShellExecute runas). `get.ps1` downloads
the latest Espresso.exe from the GitHub release and opens it. Build command is in the repo history; bump APP_VERSION
whenever bundled files change. If you're Claude helping a user who has the app, prefer telling them which Setup step
to tick over re-running scripts by hand.

### 15. Dashboard + Shell desktop style (2.7)
- `scripts/dashboard.py`: the Dashboard panel (pywebview window in the media helper; Ctrl+Alt+D, the top bar's clock
  via UI Automation, or the sidebar). Mac look = DWM acrylic backdrop (DwmExtendFrameIntoClientArea -1 + form
  BackColor black + DWMWA_SYSTEMBACKDROP_TYPE 3). `Meter` reads the speakers' peak (IAudioMeterInformation via raw COM).
  The closed page sets `body.asleep` (display:none) so hidden animations cost no CPU.
- `scripts/shell.py`: bar.json `style: shell`. Frame = click-through layered window per monitor painted with PIL +
  UpdateLayeredWindow (per-pixel alpha, 4x-supersampled corners). Space is reserved with four **app bars** per screen
  (SPI_SETWORKAREA does nothing while Explorer manages the work area). Seelen's top bar is switched off in shell.
  Panels "drop out of the frame": a window region clips the panel while it slides, its bottom corners and the curved
  joins are tiny layered windows (`Drop`). Sidebar = pywebview window over the frame's left strip (min_size must be
  passed: pywebview defaults to 200 px wide).
- Closed panels (dashboard, right panel) are **parked off screen, shown**, never hidden or clipped in place: a hidden
  window pauses its page (300-500 ms grey box on open), and a shown window clipped to nothing still paints any
  Mica/acrylic backdrop Windows gives it (pywebview sets Mica on every setting change in dark mode) as a grey box.
  A guard re-parks them if anything moves, hides or minimises them (Win+D minimises them too).
- `scripts/panel.py` (2.8): the right-hand panel (hover the frame's right edge, or the volume changes): volume and
  brightness sliders, power, notifications, background apps. Slides horizontally (window moves, region clips at the
  frame edge, layered pieces round its left corners). Top-edge hover opens the dashboard (`Dash.hover`).
- `scripts/sysctl.py` (2.8): volume (IAudioEndpointVolume, raw COM), brightness (DDC/CI via dxva2), night light (the
  CloudStore bluelightreduction blob), Bluetooth (WinRT Radios; bundle needs winrt-Windows.Devices.Radios), network,
  workspaces via **IVirtualDesktopManagerInternal (24H2 IID 53F5CA0B...)** on one worker thread (Ctrl+Win+D injection
  is ignored on some PCs and the registry desktop list is only written at sign-out), background apps (user processes
  with no visible window but a window of their own, i.e. a tray icon).
- Media follows only Spotify and YouTube Music (browser tabs count when they report an album: YouTube never does).
- Seelen's dock/top bar are hidden while a full-screen window is in front (`media.DockGuard`).

## ⚠️ Never write mouse/keyboard firmware settings
The Redragon M601 HID write (assets/rgb/redragon_m601.py) **corrupted the mouse's button mapping** on a
real PC (left click became a macro → clicks turned into drags), likely from repeated writes on every
theme switch colliding with Redragon's own OemDrv.exe. It is disabled everywhere. Only use vendor SDKs
that set *live* lighting without touching stored settings (e.g. Corsair iCUE SDK). For other brands,
tell the user the colour to set in the vendor app. Fix for affected users: vendor app → Restore defaults
→ Apply (both modes), or restore `%LOCALAPPDATA%\Espresso\m601-backup.json` *with the user's OK*.

## Gotchas (learned the hard way)
- **Seelen widgets are separate transparent WebView2 windows.** `backdrop-filter` can't see the
  desktop, only burns GPU. Fake glass with tint + gradients + inset rims (see `shared.css`).
- **Clipping:** the dock window is tall (~350 px) with no window region; icons were clipped by CSS
  ancestors. `*:has(.weg-item){overflow:visible}` fixes it. Hover magnify uses `--mx/--my/--ms`
  set on `.weg-item-drag-container` (static → no hover flicker); siblings via `+` and `:has(+ …)`.
- **Bounce** uses the individual `translate` property so it composes with the hover `transform`.
- **Auto-hide:** Seelen's hide/reveal waits for the `:root` opacity transition to finish. Keep a
  real one (`1 → 0.99`, 260 ms) or the dock never reveals. While hidden, keep the dock partly in
  place (opacity 0, `translateY(45%)`) — reveal is triggered by the cursor touching it.
- **Preview close glitch:** live thumbnails are released the moment hiding starts — exit must be a
  short root fade (110 ms) with only a tiny shrink; transparent image backgrounds. Longer feels sluggish.
- **Per-monitor size:** use `@media (max-resolution: 1.05dppx)` to override
  `--config-item-size` (e.g. 36px) on a 96-dpi secondary screen.
- Seelen settings enums are PascalCase strings (`"Never"`, `"OnOverlap"`, `"Always"`).
- Seelen data/settings live in `%APPDATA%\com.seelen.seelen-ui`; restart = kill `seelen-ui` and
  start `shell:AppsFolder\<AppID from Get-StartApps>`.
- Screenshots: call `SetProcessDpiAwarenessContext(-4)` first or captures are cropped at 125%+.
- Cursor refresh: `SystemParametersInfo(SPI_SETCURSORS, 0, NULL, 0)` — fWinIni=3 fails.
- Rainmeter .ini files are written UTF-16 so names like "Rocket League®" survive.

- **Rainmeter + OneDrive:** Rainmeter's SkinPath follows the *real* Documents folder, which is
  often `OneDrive\Documents`. The scripts resolve it via the shell (don't hardcode %USERPROFILE%\Documents).
- **Rainmeter DPI:** skins *and* WindowX/WindowY are scaled by system DPI. `gen_rainmeter.py` lays
  out in scaled units (screen width ÷ scale). Shape gradients must be defined inside the meter
  section, not `[Variables]`, or the card renders solid white. UsageMonitor's string value is the
  process name — display a Calc measure for GPU %.
- `extract-icons.ps1` overwrites existing PNGs: re-apply any trimmed/custom icons afterwards.
- **Hiding desktop icons** on recent builds: set `HKCU\...\Explorer\Advanced\HideIcons=1` and restart
  Explorer (the old SHELLDLL_DefView 0x7402 toggle no longer hits the right window).
- **Seelen preview window must fade :root to 0** on hide; parking it at 0.99 leaves an invisible
  window over the dock that breaks the dock's auto-hide reveal. (The dock itself is the opposite:
  it needs the 0.99 trick.) Keep dock `delayToHide` ≥ 200 ms.

- **Restarting Explorer drops Seelen's reserved top-bar space** (work area top goes back to 0, caption
  buttons slide under the bar). After any Explorer restart, restart Seelen UI.

- **Startup speed:** Run-key apps start late and one after another (behind Steam, Docker...), which
  kept the widgets away ~2 min. Everything Espresso starts goes in one per-user logon task
  ("Espresso Startup", no admin, priority 4 = normal); the Run key is only the fallback.
- **Lyrics:** every line must share one size and weight. Growing the current line made long lines
  re-wrap mid-animation and split. lrclib has many uploads per song (some mistimed): pick by
  matching length, then the first-line time most uploads agree on. Scroll on the lyrics = nudge.
- **Template strings:** any skin text block with `{...}` must be an f-string (the lyrics card's clip
  once shipped as literal `{top}` and showed nothing). gen check: no `{name}` left in any skin.
- **Cached renders:** wallpapers/thumbnails are cached by name; bump the `-v24`/`v24` suffix in
  walls.path_for and studio.CACHE whenever palettes change, or users keep old colours.
- **Artwork gallery:** thumbnails + gallery.json ship in assets/wallpaper/gallery (scripts/build_gallery.py);
  originals live on the `artwork-1` GitHub release and download on pick. Never stamp credits on images.
- **Artwork styling (scripts/artfx.py):** picture → screen-size base (cached) → recolour (original / theme / duotone /
  mono) → dim, blur, sat, vignette; per-picture settings in ~/.config/espresso/artwork.json. "Theme colours" uses a
  continuous hue *warp* (picture's surface→theme hue, accent→theme accent), never a per-pixel choice between two
  rotations: that left fringes on every anti-aliased edge. One-colour themes pull the picture's accent to within 40°.
  A recoloured artwork re-renders on theme switch (theme.do_wallpaper → artfx.follow_theme).
- **Themes from pictures:** artfx.theme_from reads the 16:9 crop (not the square original) and favours a contrasting
  accent; it stores the picture's real palette as `pal`/`pal2`, which walls.palette uses (each colour role picked
  at its lightness) so generated wallpapers get the artwork's colours. `dunes|pal:<id>` = a style in a picture's palette.
  Theme `wall: "art:<id>"` = the picture is that theme's wallpaper.

## Undo
`Documents\espresso-backup\*.reg` (double-click), `*.espresso-bak` next to merged configs,
Seelen `settings.backup.json` / `espresso-backup-*` folders, ExplorerBlurMica `uninstall.cmd`,
`optimize-services-UNDO.cmd`, Task Manager → Startup apps.
