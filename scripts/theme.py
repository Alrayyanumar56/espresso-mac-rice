"""Switch the whole Espresso Mac Rice to another colour theme.

    python theme.py list
    python theme.py <name>            # e.g. matcha, midnight, rose, lavender, graphite, espresso
    python theme.py <name> --no-restart   (skip restarting Seelen/Flow/RGB)
    python theme.py install-shortcuts     # Start-menu entries "Theme - <name>" (Flow Launcher finds them)

The coffee assets in this skill are the master copy. Every coffee-family colour
(hue ~5-50 deg, not grey) is re-tinted to the theme's hue, keeping its lightness, so
contrast and polish stay identical. Semantic colours (terminal ANSI red/green/...)
are left alone.
"""
import colorsys, json, os, re, shutil, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
A = os.path.join(SKILL, "assets")
THEMES = json.load(open(os.path.join(SKILL, "themes", "themes.json"), encoding="utf-8"))
HOME = os.path.expanduser("~")
USER_THEMES = os.path.join(HOME, ".config", "espresso", "user-themes.json")

def load_user_themes():
    """Themes people make in Studio (Create theme) live next to their settings and join the built-in ones."""
    try:
        mine = json.load(open(USER_THEMES, encoding="utf-8"))
    except (OSError, ValueError):
        mine = {}
    for k in [k for k, t in THEMES.items() if isinstance(t, dict) and t.get("mine")]:
        THEMES.pop(k)
    for k, t in mine.items():
        if isinstance(t, dict) and t.get("title"):
            THEMES[k] = {**t, "mine": True}

load_user_themes()
ALIASES = THEMES.get("_aliases", {})

def resolve(key):
    """A theme key as it is now: themes merged in 2.4 map to their closest successor."""
    key = (key or "").strip()
    return key if key in THEMES and not key.startswith("_") else ALIASES.get(key, key)

APPDATA, LOCAL = os.environ["APPDATA"], os.environ["LOCALAPPDATA"]
STATE = os.path.join(HOME, ".config", "espresso", "current-theme")
NO_WINDOW = 0x08000000
PY = (shutil.which("python") if getattr(sys, "frozen", False) else None) or sys.executable
STYLE_STATE = os.path.join(HOME, ".config", "espresso", "wallpaper-style")

# ---------------------------------------------------------------- colour maths
class Tint:
    """Re-tints the coffee master palette. Shades keep their lightness (so contrast never changes), but:
    - sat multiplies saturation everywhere (surfaces, glass, text);
    - vivid (0-1) lifts the mid-tones, where accents live, towards real saturation: the coffee palette
      is only ~40 % saturated, so multiplying alone could never give a theme any punch;
    - ahue gives the accents their own hue: dark surfaces take hue, light and mid shades take ahue
      (navy glass with gold highlights, teal with orange...)."""
    def __init__(self, theme):
        self.hue, self.sat = theme.get("hue"), theme.get("sat", 1.0)
        self.vivid = theme.get("vivid", min(0.8, 0.62 * self.sat) if theme.get("mine") else 0.0)
        self.ahue = theme.get("ahue")

    def rgb(self, r, g, b):
        if self.hue is None:
            return r, g, b
        h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        if s < 0.06 or not (5 / 360 <= h <= 50 / 360):   # greys and non-coffee hues stay
            return r, g, b
        base = self.hue                                  # dark = surface hue, light/mid = accent hue; a clean
        if self.ahue is not None and l >= 0.3:           # switch (a blend would pass through muddy in-between hues)
            base = self.ahue
        nh = ((base + (h * 360 - 28) * 0.6) % 360) / 360   # keep (most of) the small hue spread of the shades
        ns = min(1.0, s * self.sat)
        lift = max(0.0, 1 - abs(l - 0.6) / 0.3)          # 1 at mid-tones, 0 for deep surfaces and pale text
        ns += (max(ns, self.vivid) - ns) * lift
        nr, ng, nb = colorsys.hls_to_rgb(nh, l, ns)
        return round(nr * 255), round(ng * 255), round(nb * 255)

    def hex6(self, h):
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        return "%02X%02X%02X" % self.rgb(r, g, b)

    # -- text recolouring ---------------------------------------------------
    def text(self, s, kind="generic"):
        if self.hue is None:
            return s
        if kind == "xaml":   # #AARRGGBB or #RRGGBB
            s = re.sub(r"#([0-9A-Fa-f]{2})([0-9A-Fa-f]{6})(?![0-9A-Fa-f])", lambda m: "#" + m[1] + self.hex6(m[2]), s)
            s = re.sub(r"#([0-9A-Fa-f]{6})(?![0-9A-Fa-f])", lambda m: "#" + self.hex6(m[1]), s)
            return s
        # #RRGGBB / #RRGGBBAA (CSS order)
        s = re.sub(r"#([0-9A-Fa-f]{6})((?:[0-9A-Fa-f]{2})?)(?![0-9A-Fa-f])", lambda m: "#" + self.hex6(m[1]) + m[2], s)
        # rgb(r g b / a)  and  rgb(r, g, b)
        s = re.sub(r"rgb\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)", lambda m: "rgb(%d %d %d" % self.rgb(*map(int, m.groups())), s)
        # ANSI truecolour 38;2;r;g;b
        s = re.sub(r"38;2;(\d+);(\d+);(\d+)", lambda m: "38;2;%d;%d;%d" % self.rgb(*map(int, m.groups())), s)
        if kind == "py":     # (r, g, b) tuples
            s = re.sub(r"\((\d{1,3}),\s*(\d{1,3}),\s*(\d{1,3})\)",
                       lambda m: "(%d, %d, %d)" % self.rgb(*map(int, m.groups())), s)
        if kind == "rainmeter":
            s = "\n".join(self._rm_line(l) for l in s.split("\n"))
        return s

    def _rm_line(self, line):
        def tri(m):
            v = list(map(int, m.groups()))
            return "%d,%d,%d" % self.rgb(*v) if max(v) <= 255 else m[0]
        pat = r"(?<![\d.])(\d{1,3}),(\d{1,3}),(\d{1,3})(?![\d.])"
        if line.lstrip().startswith("Shape") and "|" in line:   # geometry before the first |
            head, tail = line.split("|", 1)
            return head + "|" + re.sub(pat, tri, tail)
        return re.sub(pat, tri, line)

    def json_colors(self, obj, skip=re.compile(r"ansi|^(bright)?(red|green|yellow|blue|purple|cyan|magenta)$", re.I)):
        if isinstance(obj, dict):
            return {k: (v if isinstance(v, str) and skip.search(k) else self.json_colors(v)) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.json_colors(v) for v in obj]
        if isinstance(obj, str):
            return self.text(obj)
        return obj

# ---------------------------------------------------------------- helpers
def read(p): return open(p, encoding="utf-8-sig").read()
def write(p, s, enc="utf-8"):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding=enc).write(s)
def ps(cmd): return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, creationflags=NO_WINDOW).stdout.strip()
def load_jsonc(p):
    t = re.sub(r"(?m)^\s*//.*$", "", read(p)); t = re.sub(r",(\s*[}\]])", r"\1", t); return json.loads(t)
def documents():
    import ctypes
    from ctypes import wintypes
    buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)
    return buf.value

def run_inprocess(src, argv, env=None):
    """Execute a script in this process with its own sys.argv (and optional env vars)."""
    old_argv, old_env = sys.argv[:], {k: os.environ.get(k) for k in (env or {})}
    sys.argv = list(argv); os.environ.update(env or {})
    try:
        exec(compile(src, argv[0], "exec"), {"__name__": "__main__", "__file__": argv[0]})
    except SystemExit as e:
        if e.code not in (None, 0):
            raise RuntimeError(str(e.code))
    finally:
        sys.argv = old_argv
        for k, v in old_env.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

def step(name, fn):
    try:
        msg = fn()
        print(f"  ✓ {name}" + (f": {msg}" if msg else ""))
    except Exception as e:
        print(f"  · {name}: skipped ({e})")

# ---------------------------------------------------------------- targets
def do_seelen(T, key, restart):
    root = os.path.join(APPDATA, "com.seelen.seelen-ui", "themes", "espresso")
    if not os.path.isdir(os.path.dirname(root)):
        raise RuntimeError("Seelen UI not set up")
    for f in os.listdir(os.path.join(A, "seelen", "theme", "styles")):
        write(os.path.join(root, "styles", f), T.text(read(os.path.join(A, "seelen", "theme", "styles", f))))
    mode_file = os.path.join(HOME, ".config", "espresso", "topbar-mode")
    if os.path.exists(mode_file) and read(mode_file).strip() == "clear":   # keep double-click clear mode
        tb = os.path.join(root, "styles", "toolbar.css")
        write(tb, read(tb).rstrip() + "\n\n" + read(os.path.join(A, "seelen", "theme", "topbar-clear.css")))
    try:                                        # Studio's Bar & dock options ride along with every theme
        sys.path.insert(0, HERE)
        import bar
        bar.write_css(tint=T.text)
    except Exception:
        pass
    if restart == "full":                       # Seelen reloads theme CSS live; restart only when asked
        app = ps("(Get-StartApps | ? Name -eq 'Seelen UI' | Select -First 1).AppID")
        subprocess.run(["taskkill", "/F", "/IM", "seelen-ui.exe"], capture_output=True, creationflags=NO_WINDOW)
        time.sleep(2)
        if app:
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app}"])
        return "restarted"

def do_accent(T, key, restart):
    import winreg, ctypes
    base = ['F0DFC8', 'E6CBA8', 'D6B48E', 'C8A27A', 'A47B55', '7A5238', '4E3424', '8B5E3C']
    pal = [T.hex6(h) for h in base]
    data = b"".join(bytes([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 0]) for h in pal)
    abgr = lambda h: 0xFF000000 | int(h[4:6], 16) << 16 | int(h[2:4], 16) << 8 | int(h[0:2], 16)
    argb = lambda h, a=0xC4: a << 24 | int(h, 16)
    accent, start = pal[3], pal[6]
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent") as k:
        winreg.SetValueEx(k, "AccentPalette", 0, winreg.REG_BINARY, data)
        winreg.SetValueEx(k, "AccentColorMenu", 0, winreg.REG_DWORD, abgr(accent))
        winreg.SetValueEx(k, "StartColorMenu", 0, winreg.REG_DWORD, abgr(start))
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as k:
        winreg.SetValueEx(k, "AccentColor", 0, winreg.REG_DWORD, abgr(accent))
        winreg.SetValueEx(k, "ColorizationColor", 0, winreg.REG_DWORD, argb(accent))
        winreg.SetValueEx(k, "ColorizationAfterglow", 0, winreg.REG_DWORD, argb(accent))
    # telling every window takes seconds (each one gets a turn): do it without holding up the switch
    def tell():
        u = ctypes.WinDLL("user32")
        u.SendMessageTimeoutW(0xFFFF, 0x1A, 0, ctypes.c_wchar_p("ImmersiveColorSet"), 2, 1500, None)
    threading.Thread(target=tell, daemon=True).start()
    return "#" + accent

def current_style():
    """'auto' = each theme's own wallpaper style; or a fixed style; or 'custom:<path>'."""
    return read(STYLE_STATE).strip() if os.path.exists(STYLE_STATE) else "auto"

def style_for(key):
    s = current_style()
    return THEMES[key].get("wall", "dunes") if s == "auto" else s

def screen_size():
    import ctypes
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass
    return ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)

def wallpaper_path(key, style):
    d = os.path.join(HOME, "Pictures", "Wallpapers")
    if style == "waves":
        legacy = os.path.join(d, "coffee-waves.jpg" if key == "espresso" else f"{key}-waves.jpg")
        return legacy
    return os.path.join(d, f"{key}-{style}.jpg")

def render_wallpaper(key, style):
    import ctypes
    if style == "auto":
        style = style_for(key)
    if style.startswith("art:"):                           # a theme paired with an artwork picture
        sys.path.insert(0, HERE)
        import artfx
        art = style[4:]
        w, h = screen_size()
        return artfx.render(art, artfx.fx_for(art), THEMES[key], w, h)
    if "|pal:" in style:                                   # a generated style in an artwork's colours
        sys.path.insert(0, HERE)
        import walls, artfx
        st, art = style.split("|pal:", 1)
        w, h = screen_size()
        return walls.save_for(f"{key}~{art}", artfx.with_palette(THEMES[key], art), st, w, h)
    if style not in ("waves", "aurora", "minimal"):        # the generated gallery (walls.py)
        sys.path.insert(0, HERE)
        import walls
        w, h = screen_size()
        return walls.save_for(key, THEMES[key], style, w, h)
    out = wallpaper_path(key, style)
    if os.path.exists(out):
        return out
    T = Tint(THEMES[key])
    src = T.text(read(os.path.join(A, "wallpaper", "wall.py" if style == "waves" else "wall_styles.py")))
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass
    w, h = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
    src = re.sub(r"W, H = \d+, \d+", f"W, H = {w}, {h}", src)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        run_inprocess(src, ["wall_theme.py", out] + ([] if style == "waves" else [style]))
    return out

def set_wallpaper(path, lock=True):
    import ctypes
    ctypes.windll.user32.SystemParametersInfoW(20, 0, path, 1)      # change it now (no broadcast wait)
    threading.Thread(target=lambda: ctypes.windll.user32.SystemParametersInfoW(20, 0, path, 3)).start()   # then tell apps
    if lock:
        set_lockscreen(path)

def set_lockscreen(path):
    path = path.replace("'", "''")                   # inside a single-quoted PowerShell string
    ps(f"""Add-Type -AssemblyName System.Runtime.WindowsRuntime
$t1=([System.WindowsRuntimeSystemExtensions].GetMethods() | ? {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
$t2=([System.WindowsRuntimeSystemExtensions].GetMethods() | ? {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' }})[0]
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]|Out-Null; [Windows.System.UserProfile.LockScreen,Windows.System.UserProfile,ContentType=WindowsRuntime]|Out-Null
$f=$t1.MakeGenericMethod([Windows.Storage.StorageFile]).Invoke($null,@([Windows.Storage.StorageFile]::GetFileFromPathAsync('{path}'))); $f.Wait()
$t2.Invoke($null,@([Windows.System.UserProfile.LockScreen]::SetImageFileAsync($f.Result))).Wait()""")

def do_wallpaper(T, key, restart):
    style = current_style()
    if style.startswith("custom:"):
        sys.path.insert(0, HERE)
        import artfx
        out = artfx.follow_theme(key)        # an artwork in theme colours / duotone / mono re-colours itself
        if out:
            write(STYLE_STATE, "custom:" + out); set_wallpaper(out, lock=False)
            return os.path.basename(out)
        return "kept your custom wallpaper"
    out = render_wallpaper(key, style_for(key))
    set_wallpaper(out, lock=False)          # the lock screen follows in the background (do_lockscreen)
    return os.path.basename(out)

def do_lockscreen(T, key, restart):
    style = current_style()
    if style.startswith("custom:"):
        set_lockscreen(style[7:])
        return "matches the wallpaper"
    set_lockscreen(render_wallpaper(key, style_for(key)))
    return "updated"

def do_terminal(T, key, restart):
    import glob
    p = glob.glob(os.path.join(LOCAL, r"Packages\Microsoft.WindowsTerminal_*\LocalState\settings.json"))[0]
    s, a = load_jsonc(p), json.load(open(os.path.join(A, "terminal", "windows-terminal.json")))
    name = "Espresso" if key == "espresso" else f"Espresso {THEMES[key]['title']}"
    sch = T.json_colors(a["schemes"][0]); sch["name"] = name
    thm = T.json_colors(a["themes"][0]); thm["name"] = name
    s["schemes"] = [x for x in s.get("schemes", []) if x.get("name") != name] + [sch]
    s["themes"] = [x for x in s.get("themes", []) if x.get("name") != name] + [thm]
    s["theme"] = name
    s.setdefault("profiles", {}).setdefault("defaults", {})["colorScheme"] = name
    write(p, json.dumps(s, indent=4))
    return name

def do_shell(T, key, restart):
    write(os.path.join(HOME, ".config", "coffee", "espresso.omp.json"), T.text(read(os.path.join(A, "terminal", "espresso.omp.json"))))
    ff = os.path.join(HOME, ".config", "fastfetch")
    write(os.path.join(ff, "config.jsonc"), T.text(read(os.path.join(A, "terminal", "fastfetch.jsonc"))
          .replace("~/.config/fastfetch/cup.txt", os.path.join(ff, "cup.txt").replace("\\", "/"))))
    if not os.path.exists(os.path.join(ff, "cup.txt")):
        shutil.copy2(os.path.join(A, "terminal", "cup.txt"), ff)
    return "prompt + fastfetch"

def do_vscode(T, key, restart):
    p = os.path.join(APPDATA, "Code", "User", "settings.json")
    s, a = load_jsonc(p), json.load(open(os.path.join(A, "vscode", "settings.json")))
    s["workbench.colorCustomizations"] = T.json_colors(a["workbench.colorCustomizations"])
    write(p, json.dumps(s, indent=4))

def do_flow(T, key, restart):
    sp = os.path.join(APPDATA, "FlowLauncher", "Settings", "Settings.json")
    if not os.path.exists(sp):
        raise RuntimeError("Flow Launcher not set up")
    name = "Espresso" if key == "espresso" else f"Espresso{THEMES[key]['title'].replace('é', 'e')}"
    write(os.path.join(APPDATA, "FlowLauncher", "Themes", name + ".xaml"), T.text(read(os.path.join(A, "flow", "Espresso.xaml")), "xaml"))
    running = "Flow.Launcher.exe" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq Flow.Launcher.exe", "/NH"],
                                                    capture_output=True, text=True, creationflags=NO_WINDOW).stdout
    if running:
        subprocess.run(["taskkill", "/F", "/IM", "Flow.Launcher.exe"], capture_output=True, creationflags=NO_WINDOW); time.sleep(1.5)
    s = json.load(open(sp, encoding="utf-8-sig")); s["Theme"] = name
    s["HideNotifyIcon"] = True               # Alt+Space opens it; no tray icon (type "settings" in it for its settings)
    write(sp, json.dumps(s, indent=2))
    if running or restart:
        exe = os.path.join(LOCAL, "FlowLauncher", "Flow.Launcher.exe")
        if os.path.exists(exe):
            subprocess.Popen([exe], creationflags=NO_WINDOW)
    return name

def do_explorer(T, key, restart):
    p = os.path.join(LOCAL, "ExplorerBlurMica", "config.ini")
    if not os.path.exists(p):
        raise RuntimeError("ExplorerBlurMica not installed")
    src = read(os.path.join(A, "explorer", "config.ini"))
    out, sec, rgb = [], None, {}
    for line in src.splitlines():          # recolour the [light]/[dark] r,g,b blocks
        m = re.match(r"\[(\w+)\]", line)
        if m: sec = m[1]
        out.append(line)
    text = "\n".join(out)
    for sec in ("light", "dark"):
        m = re.search(rf"\[{sec}\]\s*r=(\d+)\s*g=(\d+)\s*b=(\d+)", text)
        if m:
            r, g, b = T.rgb(*map(int, m.groups()))
            text = text.replace(m[0], f"[{sec}]\nr={r}\ng={g}\nb={b}")
    write(p, text + "\n", "ascii")
    return "new Explorer windows"

def do_rainmeter(T, key, restart):
    cfg = os.path.join(HOME, ".config", "espresso", "shelves.json")
    skins = os.path.join(documents(), "Rainmeter", "Skins", "Espresso")
    if not os.path.exists(cfg) or not os.path.isdir(skins):
        raise RuntimeError("no Rainmeter shelves set up")
    import contextlib, io, ctypes
    gen = os.path.join(HERE, "gen_rainmeter.py")
    rm = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Rainmeter", "Rainmeter.exe")
    marker = os.path.join(HOME, ".config", "espresso", "layout-version")
    want = re.search(r'LAYOUT_VERSION = "(\w+)"', read(gen)).group(1)
    try:   # anything that moves widgets (layout, arrangement, which ones show, versions) re-places them once
        ws = json.load(open(os.path.join(HOME, ".config", "espresso", "widgets.json"), encoding="utf-8"))
        want += "|" + json.dumps([ws.get(k) for k in ("layout", "arrange", "show", "custom_layouts")] +
                                 [(ws.get(w) or {}).get("style") for w in ("clock", "system", "lyrics", "shelves", "weather", "month", "music", "photo")] +
                                 [(ws.get("photo") or {}).get("folder")], sort_keys=True)
        try:   # the desktop style moves widgets too (the shell's sidebar takes the left edge)
            want += "|" + json.load(open(os.path.join(HOME, ".config", "espresso", "bar.json"), encoding="utf-8")).get("style", "mac")
        except (OSError, ValueError):
            pass
    except (OSError, ValueError):
        pass
    fresh = not os.path.exists(marker) or read(marker).strip() != want
    if fresh:   # new layout: Rainmeter must be closed or it writes the old positions back
        subprocess.run(["taskkill", "/F", "/IM", "Rainmeter.exe"], capture_output=True, creationflags=NO_WINDOW)
        for _ in range(30):                     # gone for real, so it gets started again below (not "refreshed")
            if not ctypes.windll.user32.FindWindowW("DummyRainWClass", None):
                break
            time.sleep(0.1)
    with contextlib.redirect_stdout(io.StringIO()):
        run_inprocess(read(gen), [gen, cfg] + (["--force-ini"] if fresh else []), env={"ESPRESSO_SKINS": skins})
    if fresh:
        write(marker, want)
    bright = wall_is_bright()
    write(BRIGHT_STATE, "1" if bright else "0")
    for dp, _, fs in os.walk(skins):
        for f in fs:
            if f.endswith((".ini", ".inc")):
                p = os.path.join(dp, f)
                text = T.text(open(p, encoding="utf-16").read(), "rainmeter")
                write(p, legible(text) if bright else text, "utf-16")
    if os.path.exists(rm):
        if not rainmeter_bang("!RefreshApp"):   # running: message it (starting Rainmeter.exe to pass a bang can
            spawn([rm])                         # leave a second Rainmeter with stale colours behind)
    return "widgets"

BRIGHT_STATE = os.path.join(HOME, ".config", "espresso", "wall-bright")

def current_wallpaper():
    import ctypes
    buf = ctypes.create_unicode_buffer(1024)
    ctypes.WinDLL("user32").SystemParametersInfoW(0x73, 1024, buf, 0)     # SPI_GETDESKWALLPAPER
    return buf.value

def wall_is_bright(path=None):
    """Is the wallpaper light where the widgets sit (the left and right thirds)? White widget text needs a
    stronger shadow there to stay readable."""
    try:
        from PIL import Image
        im = Image.open(path or current_wallpaper()).convert("L")
        im.draft("L", (192, 108)); im = im.resize((96, 54))
        px = list(im.getdata()); w = 96
        sides = [v for i, v in enumerate(px) if i % w < 32 or i % w >= 64]
        light = sum(v > 170 for v in sides) / len(sides)
        return sum(sides) / len(sides) > 140 or light > 0.45
    except Exception:
        return False

def legible(text):
    """Widget text on a light wallpaper: a slightly deeper, still soft shadow behind every line. (It used to be
    a wide, nearly black smudge that read as a dark box behind the date.)"""
    text = re.sub(r"(InlineSetting\d*=Shadow \| [-\d.]+ \| [-\d.]+ \| )([\d.]+)( \| 0,0,0,)(\d+)",
                  lambda m: f"{m[1]}{min(max(float(m[2]), 4), 6):g}{m[3]}{min(max(int(m[4]), 110), 140)}", text)
    return re.sub(r"FontEffectColor=0,0,0,\d+", "FontEffectColor=0,0,0,150", text)

def reshade(key=None):
    """After a wallpaper-only change: rebuild the widgets if the wallpaper went from dark to light or back."""
    now = "1" if wall_is_bright() else "0"
    was = read(BRIGHT_STATE).strip() if os.path.exists(BRIGHT_STATE) else "0"
    if now != was:
        key = key or (resolve(read(STATE)) if os.path.exists(STATE) else "espresso")
        if key in THEMES:
            do_rainmeter(Tint(THEMES[key]), key, True)
            return True
    return False

def rainmeter_bang(cmd):
    """Send bangs to the running Rainmeter (WM_COPYDATA). False when it isn't running."""
    import ctypes
    from ctypes import wintypes as W
    u = ctypes.WinDLL("user32")              # own copy: argtypes set here must not leak into other callers
    u.FindWindowW.restype = W.HWND
    hwnd = u.FindWindowW("DummyRainWClass", None)
    if not hwnd:
        return False
    class CDS(ctypes.Structure):
        _fields_ = [("dwData", ctypes.c_size_t), ("cbData", W.DWORD), ("lpData", ctypes.c_void_p)]
    buf = ctypes.create_unicode_buffer(cmd)
    cds = CDS(1, ctypes.sizeof(buf), ctypes.cast(buf, ctypes.c_void_p))
    u.SendMessageTimeoutW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, ctypes.c_void_p]
    u.SendMessageTimeoutW(hwnd, 0x4A, 0, ctypes.addressof(cds), 2, 3000, None)
    return True

def spawn(cmd):
    """Start a helper fully detached. A PyInstaller app that launches itself must not pass on its
    unpack folder, or the helper dies when the Espresso window closes (and deletes that folder)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_MEI", "_PYI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:   # + new process group, and out of our job object: a short-lived parent (`--theme`) would take it down
        return subprocess.Popen(cmd, env=env, close_fds=True, creationflags=NO_WINDOW | 0x00000200 | 0x01000000)
    except OSError:   # the job doesn't allow breaking away
        return subprocess.Popen(cmd, env=env, close_fds=True, creationflags=NO_WINDOW | 0x00000200)

LAMP_PS = r"""Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Devices.Lights.LampArray,Windows.Devices.Lights,ContentType=WindowsRuntime]
$null=[Windows.Devices.Enumeration.DeviceInformation,Windows.Devices.Enumeration,ContentType=WindowsRuntime]
$m=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
$op=[Windows.Devices.Enumeration.DeviceInformation]::FindAllAsync([Windows.Devices.Lights.LampArray]::GetDeviceSelector())
$t=$m.MakeGenericMethod([Windows.Devices.Enumeration.DeviceInformationCollection]).Invoke($null,@($op)); $t.Wait()
$t.Result | % { $_.Name }"""

def lamp_devices():
    """Names of keyboards/mice/etc. that Windows Dynamic Lighting can drive (any brand)."""
    try:
        return [l.strip() for l in ps(LAMP_PS).splitlines() if l.strip()]
    except Exception:
        return []

def dynamic_lighting_on():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Lighting") as k:
            return winreg.QueryValueEx(k, "AmbientLightingEnabled")[0] == 1 and winreg.QueryValueEx(k, "UseSystemAccentColor")[0] == 1
    except OSError:
        return False

def enable_dynamic_lighting():
    """Windows 11 Dynamic Lighting, solid colour = Windows accent. Live control only: nothing is
    written to device memory, so it is safe for every brand."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Lighting") as k:
        for name, val in (("AmbientLightingEnabled", 1), ("UseSystemAccentColor", 1), ("EffectType", 0), ("EffectMode", 0)):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, val)

def do_rgb(T, key, restart):
    """Keyboard & mouse lighting: Corsair (iCUE) gets the drifting gradient; any Dynamic Lighting
    device follows the Windows accent that do_accent just set. Never writes to device memory."""
    out = []
    dst = os.path.join(LOCAL, "Espresso", "espresso_rgb.py")
    if os.path.exists(dst):
        write(dst, T.text(read(os.path.join(A, "rgb", "espresso_rgb.py")), "py"))
        if restart:
            ps("Get-CimInstance Win32_Process | ? { $_.CommandLine -match 'espresso_rgb|--rgb' -and $_.ProcessId -ne $PID } | % { Stop-Process -Id $_.ProcessId -Force }")
            # start it the way the logon task does (the Run key is no longer where it lives)
            if getattr(sys, "frozen", False):
                spawn([sys.executable, "--rgb"])
            else:
                pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                spawn([pyw if os.path.exists(pyw) else sys.executable, os.path.join(HERE, "studio.py"), "--rgb"])
        out.append("Corsair")
    if dynamic_lighting_on():
        out.append("Dynamic Lighting (accent)")
    return ", ".join(out) if out else "no lighting set up (skipped)"

def do_chrome(T, key, restart):
    d = os.path.join(documents(), "espresso-themes", f"chrome-{key}")
    m = json.load(open(os.path.join(A, "chrome", "manifest.json")))
    def tint(v):
        if isinstance(v, list) and len(v) >= 3 and all(isinstance(x, int) for x in v[:3]):
            return list(T.rgb(*v[:3])) + v[3:]
        return v
    m["theme"]["colors"] = {k: tint(v) for k, v in m["theme"]["colors"].items()}
    m["name"] = f"Espresso {THEMES[key]['title']}"
    write(os.path.join(d, "manifest.json"), json.dumps(m, indent=2, ensure_ascii=False))
    return f"load unpacked from {d} (manual)"

TARGETS = [("Seelen top bar + dock", do_seelen), ("Windows accent", do_accent), ("Wallpaper", do_wallpaper),
           ("Windows Terminal", do_terminal), ("Prompt & fastfetch", do_shell), ("VS Code", do_vscode),
           ("Flow Launcher", do_flow), ("Explorer glass tint", do_explorer), ("Desktop widgets", do_rainmeter),
           ("Keyboard & mouse lighting", do_rgb), ("Chrome theme", do_chrome)]

SLOW = ("Flow Launcher", "Keyboard & mouse lighting", "Lock screen", "Chrome theme")   # nothing you see right away

def apply(key, restart=True, background=False):
    """Visible targets run side by side and count as 'done'; the slow, unseen ones (Flow restart, RGB helper,
    lock screen, Chrome) follow. With background=True (the Studio app) they finish after this returns."""
    key = resolve(key)
    if key not in THEMES or key.startswith("_"):
        sys.exit(f"unknown theme '{key}'. Try: python theme.py list")
    t = THEMES[key]; T = Tint(t)
    print(f"Switching to {t['title']}…")
    write(STATE, key)
    from concurrent.futures import ThreadPoolExecutor
    targets = TARGETS + [("Lock screen", do_lockscreen)]
    fast = [(n, f) for n, f in targets if n not in SLOW and f is not do_rainmeter]
    slow = [(n, f) for n, f in targets if n in SLOW]
    run = lambda items: [x.result() for x in [pool.submit(step, n, lambda f=f: f(T, key, restart)) for n, f in items]]
    with ThreadPoolExecutor(8) as pool:
        run(fast)
    step("Desktop widgets", lambda: do_rainmeter(T, key, restart))   # captures stdout, so not in the pool
    print(f"Done. {t['title']} is live.")
    def finish():
        with ThreadPoolExecutor(4) as p2:
            for x in [p2.submit(lambda f=f: f(T, key, restart)) for n, f in slow]:
                try: x.result()
                except Exception: pass
    if background:
        threading.Thread(target=finish, daemon=True).start()
    else:
        with ThreadPoolExecutor(4) as pool:
            run(slow)

def install_shortcuts():
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if getattr(sys, "frozen", False) or not os.path.exists(pyw):
        pyw = sys.executable
    folder = os.path.join(APPDATA, r"Microsoft\Windows\Start Menu\Programs\Espresso Themes")
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):              # themes that no longer exist
        if old.startswith("Theme - ") and old.endswith(".lnk"):
            try: os.remove(os.path.join(folder, old))
            except OSError: pass
    for key, t in THEMES.items():
        if key.startswith("_"):
            continue
        lnk = os.path.join(folder, f"Theme - {t['title'].replace('é', 'e')}.lnk")
        ps(f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}'); $s.TargetPath='{pyw}'; " +
           (f"$s.Arguments='--theme {key}'; " if getattr(sys, "frozen", False) else f"$s.Arguments='\"{os.path.abspath(__file__)}\" {key}'; ") +
           f"$s.Description='Switch to the {t['title']} theme'; $s.Save()")
    print("Start-menu shortcuts in", folder, "(search 'theme' with Alt+Space)")

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] == "list":
        cur = read(STATE).strip() if os.path.exists(STATE) else "espresso"
        for k, t in THEMES.items():
            if not k.startswith("_"):
                print(f"  {'>' if k == resolve(cur) else ' '} {t['emoji']} {k:<9} {t['blurb']}")
    elif sys.argv[1] == "install-shortcuts":
        install_shortcuts()
    else:
        apply(sys.argv[1].lower().replace("é", "e"), restart="--no-restart" not in sys.argv)
