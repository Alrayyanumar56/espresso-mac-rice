"""Top bar + dock options (Studio's "Bar & dock" page).

Settings live in ~/.config/espresso/bar.json. Two kinds of change:
  * looks (what the top bar shows, magnify, media chip, dock glass): extra CSS appended to the Espresso
    Seelen theme; Seelen reloads theme CSS live.
  * dock behaviour (position, size, auto-hide, full width, window titles): Seelen's own settings.json,
    which it only reads at start, so changing one restarts Seelen.
"""
import json, os, subprocess, time

HOME = os.path.expanduser("~")
CFG = os.path.join(HOME, ".config", "espresso", "bar.json")
SEELEN = os.path.join(os.environ.get("APPDATA", ""), "com.seelen.seelen-ui")
NO_WINDOW = 0x08000000

DEFAULT = {
    "style": "mac",         # mac (top bar + dock) | shell (a frame round the screen, a sidebar, panels from the frame)
    "shelltone": "light",   # the shell's colours: light (paper) | dark (roast) | auto (follows the wallpaper)
    "topbar": True,         # Espresso's top bar (off: no top bar)
    "dock": True,           # Espresso's dock (off: the normal Windows taskbar comes back)
    "user": "avatar",       # avatar | name | hidden      (the profile item at the top left)
    "app": "off",           # off | app | title           (the focused app's name / window title)
    "clock": "center",      # center | right
    "position": "Bottom",   # Bottom | Left | Right
    "mode": "MinContent",   # MinContent (floating) | FullWidth
    "hide": "OnOverlap",       # Never | OnOverlap | Always ("Always" could get stuck showing over windows)
    "size": 40,             # icon size, px
    "spacing": 8,           # gap between icons, px
    "titles": False,        # window titles next to icons
    "magnify": "mac",       # off | subtle | mac | big
    "media": "glass",       # glass | art | compact | hidden   (the now playing chip)
    "look": "glass",        # glass | solid | clear            (the dock's background)
    "dots": True,           # open-app dots under icons
    "sound": True,          # a soft tick when the cursor moves onto another dock icon (media.py plays it)
    "wblur": "off",         # off | blur | acrylic   (real blur behind glass widgets: rough corners, GPU cost). Was
                            # "blur" (default on) until 2.6.3: renamed so every saved setup starts with it off
    "glass": "balanced",    # clear | balanced | dark       (how see-through widget glass is)
}

CHOICES = {
    "style": ["mac", "shell"], "shelltone": ["light", "dark", "auto"], "user": ["avatar", "name", "hidden"], "app": ["off", "app", "title"], "clock": ["center", "right"],
    "position": ["Bottom", "Left", "Right"], "mode": ["MinContent", "FullWidth"], "hide": ["Never", "OnOverlap", "Always"],
    "magnify": ["off", "subtle", "mac", "big"], "wblur": ["off", "blur", "acrylic"], "glass": ["clear", "balanced", "dark"], "media": ["glass", "art", "compact", "hidden"], "look": ["glass", "solid", "clear"],
}
RANGES = {"size": (28, 72), "spacing": (2, 20)}
SEELEN_KEYS = ("position", "mode", "hide", "size", "spacing", "titles", "topbar", "dock")


def clean(cfg):
    out = dict(DEFAULT)
    for k, v in (cfg or {}).items():
        if k in CHOICES and v in CHOICES[k]:
            out[k] = v
        elif k in RANGES:
            try:
                out[k] = max(RANGES[k][0], min(RANGES[k][1], int(v)))
            except (TypeError, ValueError):
                pass
        elif k in ("titles", "dots", "topbar", "dock", "sound"):
            out[k] = bool(v)
    return out


def load():
    try:
        return clean(json.load(open(CFG, encoding="utf-8")))
    except Exception:
        return dict(DEFAULT)


def save(cfg):
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    json.dump(cfg, open(CFG, "w", encoding="utf-8"), indent=1)


# ----------------------------------------------------------------- CSS
MAGNIFY = {  # (hovered lift, scale), neighbour (shift, lift, scale), second neighbour
    "off": None,
    "subtle": ((-5, 1.12), (3, -2, 1.05), (1, 0, 1.01)),
    "mac": ((-10, 1.3), (6, -4, 1.14), (2, -1, 1.04)),
    "big": ((-16, 1.55), (10, -7, 1.26), (4, -2, 1.08)),
}


def toolbar_css(c):
    css = ["/* >>> espresso bar options >>> */"]
    user = '.ft-bar-item[data-plugin-id="@seelen/tb-user-menu"]'
    if c["user"] == "avatar":    # just the picture, round, like a menu-bar icon; the name is in its tooltip
        css.append(f"{user} .ft-bar-item-content > span {{ display: none; }}\n"
                   f"{user} img {{ border-radius: 50%; box-shadow: 0 0 0 1.5px rgb(242 232 220 / 0.35); }}")
    elif c["user"] == "hidden":
        css.append(f"{user} {{ display: none; }}")
    if c["app"] == "off":         # the open app's name/title and the inline dividers next to them
        css.append('.ft-bar-left .ft-bar-item[data-plugin-id^="@default/focused-app"],\n'
                   '.ft-bar-left .ft-bar-item:not([data-plugin-id]) { display: none !important; }')
    elif c["app"] == "app":
        css.append('.ft-bar-left .ft-bar-item[data-plugin-id="@default/focused-app-title"],\n'
                   '.ft-bar-left .ft-bar-item[data-plugin-id="@default/focused-app"] + .ft-bar-item:not([data-plugin-id]) { display: none !important; }\n'
                   '.ft-bar-left .ft-bar-item[data-plugin-id="@default/focused-app"] { font-weight: 650; }')
    if c["user"] != "name" and c["app"] != "off":   # nothing to separate from a lone picture
        css.append('.ft-bar-left .ft-bar-item[data-plugin-id="@seelen/tb-user-menu"] + .ft-bar-item:not([data-plugin-id]) { display: none !important; }')
    if c["clock"] == "right":
        css.append(".ft-bar-center { position: absolute; right: 14px; left: auto; }\n.ft-bar-right { margin-right: 160px; }")
    css.append("/* <<< espresso bar options <<< */")
    return "\n".join(css) + "\n"


def weg_css(c):
    css = ["/* >>> espresso dock options >>> */"]
    m = MAGNIFY[c["magnify"]]
    if m is None:
        css.append(".weg-item-drag-container, .weg-item-drag-container:hover, .weg-item:hover,\n"
                   ".weg-item-drag-container:hover + .weg-item-drag-container,\n"
                   ".weg-item-drag-container:hover + * + .weg-item-drag-container,\n"
                   ".weg-item-drag-container:has(+ .weg-item-drag-container:hover),\n"
                   ".weg-item-drag-container:has(+ * + .weg-item-drag-container:hover) { --mx: 0px; --my: 0px; --ms: 1; }")
    elif c["magnify"] != "mac":
        (ly, ls), (n1x, n1y, n1s), (n2x, n2y, n2s) = m
        css.append(f".weg-item-drag-container:hover, .weg-item:hover {{ --mx: 0px; --my: {ly}px; --ms: {ls}; }}\n"
                   f".weg-item-drag-container:hover + .weg-item-drag-container {{ --mx: {n1x}px; --my: {n1y}px; --ms: {n1s}; }}\n"
                   f".weg-item-drag-container:hover + * + .weg-item-drag-container {{ --mx: {n2x}px; --my: {n2y}px; --ms: {n2s}; }}\n"
                   f".weg-item-drag-container:has(+ .weg-item-drag-container:hover) {{ --mx: {-n1x}px; --my: {n1y}px; --ms: {n1s}; }}\n"
                   f".weg-item-drag-container:has(+ * + .weg-item-drag-container:hover) {{ --mx: {-n2x}px; --my: {n2y}px; --ms: {n2s}; }}")
    if c["look"] == "solid":
        css.append(".taskbar { background: linear-gradient(180deg, rgb(46 32 26 / 0.97), rgb(26 18 14 / 0.97)) !important; }")
    elif c["look"] == "clear":
        css.append(".taskbar { background: rgb(20 14 11 / 0.10) !important; box-shadow: inset 0 0 0 1px rgb(255 240 220 / 0.10) !important; }\n"
                   ".taskbar::after { opacity: 0; }")
    if c.get("style") == "shell" and c.get("shelltone", "light") == "light":   # the dock matches the shell's paper
        css.append(".taskbar { background: linear-gradient(180deg, rgb(250 244 236 / 0.94), rgb(242 233 222 / 0.94)) !important;\n"
                   "  box-shadow: inset 0 1px 0 rgb(255 255 255 / 0.9), inset 0 0 0 0.5px rgb(120 82 56 / 0.18), 0 12px 30px -12px rgb(40 26 18 / 0.35) !important; }\n"
                   ".weg-item-overlay .weg-item-open-sign { background-color: rgb(122 82 56 / 0.55) !important; }\n"
                   ".horizontal .weg-item-overlay .weg-item-open-sign.weg-item-open-sign-focused { background-color: rgb(122 82 56) !important; box-shadow: none !important; }\n"
                   ".weg-separator { background-color: rgb(122 82 56 / 0.25) !important; }")
    if not c["dots"]:
        css.append(".weg-item-overlay .weg-item-open-sign { opacity: 0 !important; }")
    chip = ".weg-item.media-session-container"
    if c["media"] == "hidden":
        css.append(f"{chip} {{ display: none !important; }}")
    elif c["media"] == "compact":   # just the cover and the buttons
        css.append(f"{chip} .media-session-title {{ display: none; }}\n"
                   f"{chip} {{ max-width: calc(var(--config-item-size) * 2.4 + var(--config-space-between-items)) !important; }}")
    elif c["media"] == "art":        # the song's own colours: a stronger, less dimmed cover wash
        css.append(f"{chip} .media-session-blurred-thumbnail {{ filter: blur(10px) saturate(1.8) brightness(0.85) !important; opacity: 1 !important; }}\n"
                   f"{chip} .media-session-blurred-thumbnail-container::after {{ background: linear-gradient(90deg, rgb(0 0 0 / 0.05), rgb(0 0 0 / 0.30)) !important; }}")
    css.append("/* <<< espresso dock options <<< */")
    return "\n".join(css) + "\n"


# ----------------------------------------------------------------- apply
def theme_root():
    return os.path.join(SEELEN, "themes", "espresso", "styles")


def write_css(c=None, tint=None):
    """Append the option CSS to the installed theme files (call after the theme CSS is written)."""
    c = c or load()
    root = theme_root()
    if not os.path.isdir(root):
        return False
    t = tint or (lambda s: s)
    for name, fn in (("toolbar.css", toolbar_css), ("weg.css", weg_css)):
        p = os.path.join(root, name)
        if not os.path.exists(p):
            continue
        s = open(p, encoding="utf-8").read()
        tag = "/* >>> espresso bar options >>> */" if name == "toolbar.css" else "/* >>> espresso dock options >>> */"
        end = tag.replace(">>>", "<<<")
        if tag in s:   # replace the previous block
            a, b = s.index(tag), s.index(end, s.index(tag)) + len(end)
            s = s[:a].rstrip() + s[b:]
        open(p, "w", encoding="utf-8").write(s.rstrip() + "\n\n" + t(fn(c)))
    return True


def seelen_settings(c):
    return {"position": c["position"], "mode": c["mode"], "hideMode": c["hide"], "size": c["size"],
            "spaceBetweenItems": c["spacing"], "showWindowTitle": c["titles"]}


UNUSED = ("@seelen/apps-menu", "@seelen/task-switcher", "@seelen/flyouts", "@seelen/calendar-popup")   # start menu, Alt+Tab, volume pop-ups, calendar (the Espresso Dashboard has one)


def write_seelen(c):
    """Returns True when Seelen's dock settings changed (so it needs a restart)."""
    p = os.path.join(SEELEN, "settings.json")
    if not os.path.exists(p):
        return False
    d = json.load(open(p, encoding="utf-8"))
    weg = d.setdefault("byWidget", {}).setdefault("@seelen/weg", {"enabled": True})
    tb = d["byWidget"].setdefault("@seelen/fancy-toolbar", {"enabled": True})
    want = {**seelen_settings(c), "enabled": c["dock"]}
    lean = [w for w in UNUSED if w not in d["byWidget"]]
    top = c["topbar"] and c.get("style") != "shell"      # the shell's frame and sidebar replace the top bar
    if all(weg.get(k) == v for k, v in want.items()) and tb.get("enabled", True) == top and not lean:
        return False
    for w in lean:                       # parts of Seelen Espresso doesn't use: each one is a browser process in memory
        d["byWidget"][w] = {"enabled": False}
    weg.update(want)
    tb["enabled"] = top
    tmp = p + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), indent=2)
    os.replace(tmp, p)
    return True


def restart_seelen():
    slu = None
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-AppxPackage *SeelenUI*).InstallLocation"], capture_output=True, text=True,
                             creationflags=NO_WINDOW, timeout=20).stdout.strip()
        if out and os.path.exists(os.path.join(out, "slu.exe")):
            slu = os.path.join(out, "slu.exe")
    except Exception:
        pass
    if slu:
        subprocess.run([slu, "restart"], capture_output=True, creationflags=NO_WINDOW, timeout=30)
        return True
    return False


def native_taskbar(show):
    """Show the normal Windows taskbar (always on top), or tuck it away again. Seelen hides it while its dock
    is on and doesn't bring it back when the dock is switched off, so Espresso does."""
    import ctypes
    from ctypes import wintypes as W
    u, sh = ctypes.windll.user32, ctypes.windll.shell32
    class ABD(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("hWnd", W.HWND), ("uCallbackMessage", W.UINT), ("uEdge", W.UINT),
                    ("rc", W.RECT), ("lParam", W.LPARAM)]
    u.FindWindowW.restype = W.HWND
    for cls in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        h = u.FindWindowW(cls, None)
        if not h:
            continue
        if cls == "Shell_TrayWnd":
            abd = ABD(ctypes.sizeof(ABD), h); abd.lParam = 2 if show else 1      # ABS_ALWAYSONTOP / ABS_AUTOHIDE
            sh.SHAppBarMessage(10, ctypes.byref(abd))                           # ABM_SETSTATE
        u.ShowWindow(h, 5 if show else 0)

def ensure_taskbar():
    """At sign-in: with Espresso's dock off, make sure the Windows taskbar is there."""
    if not load()["dock"]:
        native_taskbar(True)

def apply(cfg, tint=None):
    """Save and apply. Returns 'restarted' if Seelen had to restart for dock behaviour changes."""
    c = clean({**load(), **(cfg or {})})
    save(c)
    write_css(c, tint)
    if write_seelen(c):
        if c["dock"]:
            native_taskbar(False)
        restart_seelen()
        if not c["dock"]:
            time.sleep(6)                 # Seelen hides the taskbar as it starts: bring it back after that
            native_taskbar(True)
        top = c["topbar"] and c.get("style") != "shell"
        print("  ✓ " + ("Espresso dock on" if c["dock"] else "Windows taskbar on") + (", top bar on" if top else ", top bar off"))
        return "restarted"
    print("  ✓ Updated")
    return "live"
