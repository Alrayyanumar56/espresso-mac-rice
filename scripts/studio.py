"""Espresso Studio: a small local app to switch themes, wallpapers and edit the desktop app panels.

Runs a tiny server on 127.0.0.1 (never the network) and opens it as an Edge app window.
Closes itself a few seconds after the window is closed.

    python studio.py            # or the packaged "Espresso Studio.exe"
"""
# stdlib modules used by theme.py are imported here so a frozen exe bundles them
import secrets
import base64, colorsys, contextlib, glob, hashlib, http.server, io, json, os, re, shutil, socket
import subprocess, sys, tempfile, threading, time, urllib.parse, urllib.request, webbrowser, winreg, ctypes  # noqa: F401
from ctypes import wintypes  # noqa: F401

for _s in (sys.stdout, sys.stderr):   # output sent to a file or pipe defaults to the ANSI code page, which has no ✓:
    try:                              # every theme step then "failed" on its own progress print
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
HOME = os.path.expanduser("~")
LOCAL = os.environ["LOCALAPPDATA"]
CACHE = os.path.join(LOCAL, "Espresso", "studio-cache", "v24")   # new folder when theme colours change
NO_WINDOW = 0x08000000

APP_VERSION = "2.7.0"
INSTALL = os.environ.get("ESPRESSO_INSTALL") or os.path.join(LOCAL, "Espresso")   # override: tests only

# ----------------------------------------------------------------- fast install
# The download is one self-unpacking exe, which costs ~2.5 s at every start. So it installs itself once as a
# folder app: %LOCALAPPDATA%\Espresso\Espresso.exe (the small bootloader) + _internal\ (Python, libraries,
# Espresso's files). Every shortcut, startup task and dock pin already points at that Espresso.exe, so they
# all start in ~0.5 s from then on. A newer download replaces the folder and restarts the helpers.
def _is_fast():
    return getattr(sys, "frozen", False) and os.path.basename(getattr(sys, "_MEIPASS", "")).lower() == "_internal"

def _espresso_procs():
    """[(pid, args)] of the other installed Espresso processes (WMI via PowerShell: no extra modules)."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "Get-CimInstance Win32_Process -Filter \"Name='Espresso.exe'\" | % { \"$($_.ProcessId)`t$($_.ExecutablePath)`t$($_.CommandLine)\" }"],
                             capture_output=True, text=True, creationflags=NO_WINDOW, timeout=30).stdout
    except Exception:
        return []
    res = []
    for line in out.splitlines():
        pid, path, cmd = (line.split("\t") + ["", ""])[:3]
        if pid.strip().isdigit() and int(pid) != os.getpid() and os.path.normcase(path).startswith(os.path.normcase(INSTALL)):
            res.append((int(pid), cmd))
    return res

def _detached(cmd):
    """Start another copy of the app fully on its own. It must not inherit this self-unpacking exe's _MEI/_PYI
    variables: it would run out of the temp folder this exe deletes as it exits, and crash later (that is how
    the music and top bar helpers died after every update)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_MEI", "_PYI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    flags = 0x00000008 | 0x00000200            # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    try:
        return subprocess.Popen(cmd, env=env, close_fds=True, creationflags=flags | 0x01000000)   # + out of our job
    except OSError:
        return subprocess.Popen(cmd, env=env, close_fds=True, creationflags=flags)

def install_fast():
    """Run by the self-unpacking exe: install (or update) the folder app, then hand over to it. Returns its path,
    or None when there is nothing to install (a dev run, or the fast build itself)."""
    if not getattr(sys, "frozen", False) or _is_fast():
        return None
    src = os.path.join(sys._MEIPASS, "fast", "Espresso.exe")
    exe, internal = os.path.join(INSTALL, "Espresso.exe"), os.path.join(INSTALL, "_internal")
    stamp = os.path.join(internal, "ESPRESSO_VERSION")
    if not os.path.exists(src):
        return None
    if os.path.exists(stamp) and open(stamp).read().strip() == APP_VERSION and os.path.exists(exe) and os.path.getsize(exe) < 30_000_000:
        return exe
    k32 = ctypes.windll.kernel32
    mutex = k32.CreateMutexW(None, False, "Local\\EspressoUnpack")
    k32.WaitForSingleObject(mutex, 180000)
    try:
        if os.path.exists(stamp) and open(stamp).read().strip() == APP_VERSION:
            return exe
        helpers, procs = [], _espresso_procs()
        kill = lambda pid: subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, creationflags=NO_WINDOW)
        for pid, cmd in procs:                 # background helpers restart on the new version
            for flag in ("--media", "--topbar", "--rgb"):
                if flag in cmd:
                    if flag not in helpers:
                        helpers.append(flag)
                    kill(pid)
        time.sleep(0.6)
        os.makedirs(INSTALL, exist_ok=True)
        if os.path.isdir(internal):
            old = internal + ".old"
            shutil.rmtree(old, ignore_errors=True)
            try:
                os.rename(internal, old)
            except OSError:                    # still in use (an open Studio window of the old fast build)
                for pid, _ in procs:
                    kill(pid)
                time.sleep(0.8)
                os.rename(internal, old)
            shutil.rmtree(old, ignore_errors=True)
        shutil.copytree(sys._MEIPASS, internal, ignore=shutil.ignore_patterns("fast"), dirs_exist_ok=True)
        if os.path.exists(exe):
            old_exe = exe + ".old"
            try:
                if os.path.exists(old_exe): os.remove(old_exe)
            except OSError:                                 # still running (an open Studio window): another name
                old_exe = exe + f".old-{int(time.time())}"
            os.rename(exe, old_exe)                         # works even when exe is a running file
        shutil.copy2(src, exe)
        open(stamp, "w").write(APP_VERSION)
        return exe
    except Exception:
        return None
    finally:
        try:   # whatever happened, the helpers that were running come back
            run = exe if os.path.exists(exe) else sys.executable
            hs = helpers if "helpers" in locals() else []
            for flag in ([f for f in hs if f != "--topbar"] if "--media" in hs else hs):   # --media brings the top bar
                _detached([run, flag])
        except Exception:
            pass
        k32.ReleaseMutex(mutex); k32.CloseHandle(mutex)

if getattr(sys, "frozen", False) and not _is_fast() and "--no-fast" not in sys.argv:
    _fast = install_fast()
    if _fast:
        _detached([_fast] + sys.argv[1:])
        sys.exit(0)
if _is_fast():                                          # tidy up after an update
    for _p in [os.path.join(INSTALL, "_internal.old")] + glob.glob(os.path.join(INSTALL, "Espresso.exe.*")):   # .old, old .bak copies
        try:
            shutil.rmtree(_p) if os.path.isdir(_p) else os.remove(_p)
        except OSError:
            pass

def skill_dir():
    if getattr(sys, "frozen", False):
        app = os.path.join(LOCAL, "Espresso", "app")
        stamp = os.path.join(app, "VERSION")
        current = lambda: os.path.exists(stamp) and open(stamp).read().strip() == APP_VERSION
        if not current():
            # helpers start together at login: let one unpack at a time (a named mutex), the rest reuse it
            k32 = ctypes.windll.kernel32
            mutex = k32.CreateMutexW(None, False, "Local\\EspressoUnpack")
            k32.WaitForSingleObject(mutex, 120000)
            try:
                if not current():
                    if os.path.isdir(app):
                        shutil.rmtree(app, ignore_errors=True)
                    shutil.copytree(os.path.join(sys._MEIPASS, "espresso"), app, dirs_exist_ok=True)
                    open(stamp, "w").write(APP_VERSION)
            finally:
                k32.ReleaseMutex(mutex); k32.CloseHandle(mutex)
        return app
    cands = [os.environ.get("ESPRESSO_SKILL"),
             os.path.dirname(os.path.dirname(os.path.abspath(__file__))) if not getattr(sys, "frozen", False) else None,
             os.path.join(HOME, ".claude", "skills", "espresso-mac-rice")]
    for c in cands:
        if c and os.path.exists(os.path.join(c, "scripts", "theme.py")):
            return c
    raise SystemExit("Espresso skill folder not found (~/.claude/skills/espresso-mac-rice).")

SKILL = skill_dir()
GALLERY_DIR = os.path.join(SKILL, "assets", "wallpaper", "gallery")
ARTWORK = os.path.join(HOME, "Pictures", "Wallpapers", "Artwork")

def artfx_mod():
    sys.path.insert(0, os.path.join(SKILL, "scripts"))
    import artfx
    return artfx

def gallery():
    return artfx_mod().gallery()

def use_artwork(art_id, fx=None, match=None):
    """Set an artwork picture as the wallpaper, with its effects (saved per picture). With 'match' on (the
    default), the whole theme follows the picture too: bar, dock, widgets and apps in its colours."""
    af = artfx_mod(); st = af.load_state()
    it = af.need(art_id)                              # unknown picture: stop here, with a clear message
    if fx is not None and af.clean_fx(fx)["colour"] != "original":
        match = False     # recolouring into the theme and making the theme from the picture undo each other
    if fx is not None:
        st["fx"][art_id] = {k: fx[k] for k in af.DEFAULT if k in fx}
    if match is not None:
        st["match"] = bool(match)
    st["current"] = art_id; af.save_state(st)
    if st.get("match", True):
        return art_theme(art_id, (st.get("variants") or {}).get(art_id, 0))
    w, h = theme.screen_size()
    out = af.render(art_id, af.fx_for(art_id, st), theme.THEMES[current_theme()], w, h)
    theme.write(theme.STYLE_STATE, "custom:" + out)
    theme.set_wallpaper(out)
    print(f"  \u2713 Wallpaper: {it['title']} by {it['artist']}")
    if theme.reshade():
        print("  \u2713 Widgets: shadows adjusted to the picture")

def art_theme(art_id, variant=0):
    """Make (or refresh) a theme from a picture's colours, with the picture as its wallpaper, and switch to it.
    variant picks one of artfx.theme_variants (0 = the signature mix)."""
    af = artfx_mod()
    from PIL import Image
    it = af.need(art_id)
    vs = af.theme_variants(af.look(art_id), it["title"])   # same colours the editor showed (no download needed)
    variant = max(0, min(int(variant), len(vs) - 1))
    name, _, t = vs[variant]
    t = dict(t, title=it["title"] if name == "Signature" else f"{it['title']} · {name}")
    t.update(wall="art:" + art_id, art=art_id, blurb=f"from {it['title']} by {it['artist']}")
    key = "my-" + art_id[:40]
    mine = user_themes(); mine[key] = t; save_user_themes(mine); forget_renders(key)
    theme.load_user_themes()
    st = af.load_state(); st["current"] = art_id; st.setdefault("variants", {})[art_id] = variant; af.save_state(st)
    theme.write(theme.STYLE_STATE, "auto")         # the theme's own wallpaper is the picture (with its effects)
    theme.apply(key, background=True)
    return key
sys.path.insert(0, os.path.join(SKILL, "scripts"))
import importlib.util
_spec = importlib.util.spec_from_file_location("theme", os.path.join(SKILL, "scripts", "theme.py"))
theme = importlib.util.module_from_spec(_spec); sys.modules["theme"] = theme; _spec.loader.exec_module(theme)

SHELVES = os.path.join(HOME, ".config", "espresso", "shelves.json")
STYLES = ["waves", "aurora", "minimal"]
JOB = {"busy": False, "log": [], "title": ""}
LAST_PING = [time.time()]

def ps_file(script, *args):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, *args],
                          capture_output=True, text=True, creationflags=NO_WINDOW)

def current_theme():
    key = theme.resolve(theme.read(theme.STATE)) if os.path.exists(theme.STATE) else "espresso"
    return key if key in theme.THEMES else "espresso"

def icons_dir():
    return os.path.join(theme.documents(), "Rainmeter", "Skins", "Espresso", "@Resources", "icons")

# ---------------------------------------------------------------- jobs
class _Log(io.TextIOBase):
    def write(self, s):
        for line in s.splitlines():
            if line.strip():
                JOB["log"].append(line.rstrip())
        return len(s)

def run_job(title, fn):
    if JOB["busy"]:
        return False
    JOB.update(busy=True, log=[], title=title)
    def worker():
        try:
            with contextlib.redirect_stdout(_Log()):
                fn()
        except (Exception, SystemExit) as e:          # SystemExit: theme.apply's "unknown theme"
            JOB["log"].append(f"Error: {e}")
        finally:
            JOB["busy"] = False
    threading.Thread(target=worker, daemon=True).start()
    return True

def walls_mod():
    sys.path.insert(0, os.path.join(SKILL, "scripts"))
    import walls
    return walls

def gen_mod():
    if "gen_rainmeter" not in sys.modules:
        s = importlib.util.spec_from_file_location("gen_rainmeter", os.path.join(SKILL, "scripts", "gen_rainmeter.py"))
        m = importlib.util.module_from_spec(s); sys.modules["gen_rainmeter"] = m; s.loader.exec_module(m)
    return sys.modules["gen_rainmeter"]

def thumb(key, style, w=480):
    """Small previews are drawn directly at preview size: instant, no full-size render."""
    if style == "auto":
        style = theme.THEMES[key].get("wall", "dunes")
    if style.startswith("art:"):
        return os.path.join(artfx_mod().GALLERY_DIR, "thumbs", re.sub(r"[^a-z0-9-]", "", style[4:]) + ".jpg")
    os.makedirs(CACHE, exist_ok=True)
    out = os.path.join(CACHE, f"v2-{key}-{style.replace('|pal:', '~')}-{w}.jpg")
    if not os.path.exists(out):
        wm = walls_mod()
        if "|pal:" in style:
            st, art = style.split("|pal:", 1)
            wm.render(artfx_mod().with_palette(theme.THEMES[key], art), st, w, w * 9 // 16).save(out, quality=86)
        elif style in wm.STYLES:
            wm.render(theme.THEMES[key], style, w, w * 9 // 16).save(out, quality=86)
        else:
            from PIL import Image
            im = Image.open(theme.render_wallpaper(key, style)).convert("RGB"); im.thumbnail((w, w)); im.save(out, quality=86)
    return out

def prewarm():
    """In the background: every preview, then each theme's own wallpaper at screen size, so switching is instant."""
    time.sleep(2)
    try: artfx_mod().tidy_downloads()
    except Exception: pass
    wm = walls_mod()
    try:
        for k in [k for k in theme.THEMES if not k.startswith("_")]:
            thumb(k, "auto")
        cur = current_theme()
        for s in wm.STYLES:
            thumb(cur, s)
        w, h = theme.screen_size()
        for k in [k for k in theme.THEMES if not k.startswith("_")]:
            if JOB["busy"]:
                time.sleep(3)
            if not theme.THEMES[k].get("wall", "dunes").startswith("art:"):     # pictures download on use
                wm.save_for(k, theme.THEMES[k], theme.THEMES[k].get("wall", "dunes"), w, h)
    except Exception:
        pass

def icon_png(path):
    os.makedirs(os.path.join(CACHE, "icons"), exist_ok=True)
    out = os.path.join(CACHE, "icons", hashlib.sha1(path.lower().encode()).hexdigest()[:16] + ".png")
    if not os.path.exists(out):
        ps_file(os.path.join(SKILL, "scripts", "icon-for.ps1"), "-Path", path, "-Out", out)
    return out if os.path.exists(out) else None

def discover_apps():
    roots = [os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs"),
             os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs"),
             theme.ps("[Environment]::GetFolderPath('Desktop')"), os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Desktop")]
    seen, apps = set(), []
    skip = re.compile(r"uninstall|readme|help|website|documentation|license|release notes", re.I)
    for r in roots:
        for p in glob.glob(os.path.join(r, "**", "*.lnk"), recursive=True) + glob.glob(os.path.join(r, "*.url")):
            name = os.path.splitext(os.path.basename(p))[0]
            if skip.search(name) or name.lower() in seen:
                continue
            seen.add(name.lower()); apps.append({"label": name, "path": p})
    return sorted(apps, key=lambda a: a["label"].lower())

def normalise_icon(src, dst):
    from PIL import Image
    im = Image.open(src).convert("RGBA")
    bb = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    if bb: im = im.crop(bb)
    w, h = im.size; s = max(w, h)
    c = Image.new("RGBA", (s, s), (0, 0, 0, 0)); c.alpha_composite(im, ((s - w) // 2, (s - h) // 2))
    c.resize((192, 192), Image.LANCZOS).save(dst)

def save_shelves(cfg):
    os.makedirs(icons_dir(), exist_ok=True)
    for g in cfg["groups"]:
        for it in g["items"]:
            if not it.get("icon") or not os.path.exists(os.path.join(icons_dir(), it["icon"])):
                name = re.sub(r"[^\w]+", "_", it["label"]).strip("_") + "_" + hashlib.sha1(it["path"].lower().encode()).hexdigest()[:6] + ".png"
                src = icon_png(it["path"])
                if src:
                    normalise_icon(src, os.path.join(icons_dir(), name))
                    it["icon"] = name
                print(f"  icon for {it['label']}")
    os.makedirs(os.path.dirname(SHELVES), exist_ok=True)
    json.dump(cfg, open(SHELVES, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    key = current_theme()
    theme.step("Desktop widgets", lambda: theme.do_rainmeter(theme.Tint(theme.THEMES[key]), key, True))
    print("Saved.")

# ---------------------------------------------------------------- http
# Studio's server is only for its own window: the window opens /?t=TOKEN, which swaps the token for a
# SameSite=Strict cookie. Other web pages can't send that cookie (127.0.0.1 is another site to them), and a
# Host check stops DNS rebinding, so nothing but the Studio window can call the API.
TOKEN = secrets.token_urlsafe(24)
PORT = [0]

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _allowed(self):
        host = (self.headers.get("Host") or "").lower()
        if PORT[0] and host not in (f"127.0.0.1:{PORT[0]}", f"localhost:{PORT[0]}"):
            return False
        if self.command == "POST":
            ct = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ct != "application/json" and urllib.parse.urlparse(self.path).path != "/api/custom":
                return False
        u = urllib.parse.urlparse(self.path)
        if self.command == "GET" and u.path == "/" and dict(urllib.parse.parse_qsl(u.query)).get("t") == TOKEN:
            return True
        cookies = dict(c.strip().split("=", 1) for c in (self.headers.get("Cookie") or "").split(";") if "=" in c)
        return secrets.compare_digest(cookies.get("esp", ""), TOKEN)

    def do_GET(self):
        if not self._allowed():
            return self._send(403, {"error": "forbidden"})
        try:
            return self._get()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (Exception, SystemExit) as e:      # artfx.item() exits on an unknown picture
            try: self._send(500, {"error": str(e)})
            except Exception: pass

    def do_POST(self):
        if not self._allowed():
            return self._send(403, {"error": "forbidden"})
        try:
            return self._post()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (Exception, SystemExit) as e:      # artfx.item() exits on an unknown picture
            try: self._send(500, {"error": str(e)})
            except Exception: pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False).encode()
        if isinstance(body, str): body = body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        if getattr(self, "_cookie", False):
            self.send_header("Set-Cookie", f"esp={TOKEN}; Path=/; HttpOnly; SameSite=Strict")
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)

    def _file(self, path, ctype):
        if not path or not os.path.exists(path): return self._send(404, {"error": "not found"})
        self._send(200, open(path, "rb").read(), ctype)

    def _json(self):
        n = int(self.headers.get("Content-Length", 0)); return json.loads(self.rfile.read(n) or b"{}")

    def _get(self):
        u = urllib.parse.urlparse(self.path); q = dict(urllib.parse.parse_qsl(u.query))
        LAST_PING[0] = time.time()
        if u.path == "/":
            self._cookie = True
            return self._file(os.path.join(SKILL, "scripts", "studio_ui.html"), "text/html; charset=utf-8")
        if u.path == "/api/ping":
            return self._send(200, {"ok": True})
        if u.path == "/api/bar":
            import bar
            return self._send(200, {"cfg": bar.load()})
        if u.path == "/api/state":
            cur = current_theme(); T = theme.Tint(theme.THEMES[cur])
            sw = lambda t: ["#" + theme.Tint(t).hex6(h) for h in ("1A120E", "6F4E37", "C8A27A", "EADBC8")]
            themes = [{"key": k, "title": t["title"], "blurb": t["blurb"], "wall": t.get("wall", "dunes"), "swatches": sw(t),
                       "hue": t.get("hue"), "sat": t.get("sat", 1.0), "hue2": t.get("hue2"), "mine": bool(t.get("mine")),
                       "accent": "#" + theme.Tint(t).hex6("C8A27A")} for k, t in theme.THEMES.items() if not k.startswith("_")]
            wm_ = walls_mod()
            styles = [{"key": k, "title": a, "blurb": b, "cat": getattr(wm_, "CATEGORY", {}).get(k, "abstract")} for k, (a, b) in wm_.STYLES.items()
                      if k not in getattr(wm_, "HIDDEN", ()) or k == theme.current_style()]
            customs = sorted(glob.glob(os.path.join(HOME, "Pictures", "Wallpapers", "custom", "*")))
            shelves = json.load(open(SHELVES, encoding="utf-8")) if os.path.exists(SHELVES) else {"name": "", "groups": []}
            return self._send(200, {"themes": themes, "current": cur, "style": theme.current_style(), "styles": styles,
                                    "accent": "#" + T.hex6("C8A27A"), "deep": "#" + T.hex6("120C09"), "panel": "#" + T.hex6("1A120E"),
                                    "line": "#" + T.hex6("3B271B"), "cream": "#" + T.hex6("EADBC8"),
                                    "customs": customs, "gallery": [{k: i[k] for k in ("id", "title", "artist")} for i in gallery()["items"]],
                                    "art": {"current": artfx_mod().load_state().get("current"), "fx": artfx_mod().load_state().get("fx", {}),
                                            "match": artfx_mod().load_state().get("match", True), "variants": artfx_mod().load_state().get("variants", {}),
                                            "colours": [{"key": k, "title": a, "blurb": b} for k, (a, b) in artfx_mod().COLOURS.items()]}, "shelves": shelves, "job": JOB, "rotate": rotate_cfg().get("every", "off"),
                                    "schedule": {k: v for k, v in schedule_cfg().items() if k != "done"}})
        if u.path == "/api/widgets":
            return self._send(200, widget_state())
        if u.path == "/ui.css" or u.path == "/ui.js":
            return self._file(os.path.join(SKILL, "scripts", "studio_ui" + os.path.splitext(u.path)[1]),
                              "text/css" if u.path.endswith("css") else "application/javascript")
        if u.path == "/api/setup":
            import setup_steps
            done = json.load(open(setup_steps.DONE)) if os.path.exists(setup_steps.DONE) else {}
            return self._send(200, {"steps": [{"id": i, "title": a, "desc": b, "default": c, "admin": d, "done": i in done}
                                              for i, a, b, c, d, _ in setup_steps.STEPS], "installed": bool(done)})
        if u.path == "/api/job":
            return self._send(200, JOB)
        if u.path == "/api/apps":
            return self._send(200, discover_apps())
        if u.path == "/artprev":    # live preview of an artwork with effects, in the current theme
            af = artfx_mod(); art = re.sub(r"[^a-z0-9-]", "", q.get("id", ""))
            fx = af.clean_fx({k: q[k] for k in af.DEFAULT if k in q})
            try:
                im = af.apply(af.preview_base(art), fx, theme.THEMES[current_theme()])
                buf = io.BytesIO(); im.save(buf, "JPEG", quality=84); data = buf.getvalue()
                self.send_response(200); self.send_header("Content-Type", "image/jpeg"); self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(data); return
            except Exception as e:
                return self._send(500, {"error": str(e)})
        if u.path == "/artpalette":  # the theme a picture would make, as swatches
            af = artfx_mod(); art = re.sub(r"[^a-z0-9-]", "", q.get("id", ""))
            img = af.look(art)                     # instant: the editor never waits for the 8K download
            sw = lambda t: ["#" + theme.Tint(t).hex6(h) for h in ("1A120E", "4E3424", "A47B55", "C8A27A", "EADBC8")]
            vs = af.theme_variants(img)
            return self._send(200, {"swatches": sw(vs[0][2]), "variants": [{"name": n, "note": d, "swatches": sw(t)} for n, d, t in vs],
                                    "palette": ["#" + c for c in (vs[0][2].get("pal", []) + vs[0][2].get("pal2", []))][:8]})
        if u.path == "/galthumb":
            name = re.sub(r"[^a-z0-9-]", "", q.get("id", ""))
            return self._file(os.path.join(GALLERY_DIR, "thumbs", name + ".jpg"), "image/jpeg")
        if u.path == "/thumb":
            try: return self._file(thumb(q["theme"], q.get("style", "auto"), int(q.get("w", 480))), "image/jpeg")
            except Exception as e: return self._send(500, {"error": str(e)})
        if u.path == "/thumbx":     # live preview while making a theme (not cached)
            try:
                t = {"hue": float(q["hue"]) if q.get("hue", "") != "" else None, "sat": float(q.get("sat", 1)),
                     "hue2": float(q["hue2"]) if q.get("hue2", "") != "" else None}
                if t["hue2"] is None: t.pop("hue2")
                buf = io.BytesIO(); walls_mod().render(t, q.get("style", "mesh"), 480, 270).save(buf, "JPEG", quality=86)
                return self._send(200, buf.getvalue(), "image/jpeg")
            except Exception as e:
                return self._send(500, {"error": str(e)})
        if u.path == "/custom":
            p = q.get("path", "")
            if os.path.dirname(os.path.abspath(p)) != os.path.join(HOME, "Pictures", "Wallpapers", "custom"):
                return self._send(403, {"error": "forbidden"})
            return self._file(p, "image/jpeg")
        if u.path == "/icon":
            return self._file(icon_png(q.get("path", "")), "image/png")
        if u.path == "/shelficon":
            return self._file(os.path.join(icons_dir(), os.path.basename(q.get("name", ""))), "image/png")
        self._send(404, {"error": "not found"})

    def _post(self):
        u = urllib.parse.urlparse(self.path); LAST_PING[0] = time.time()
        if u.path == "/api/theme":
            key = theme.resolve(str(self._json().get("key", "")))
            if key not in theme.THEMES:
                return self._send(404, {"error": f"No theme called '{key}'"})
            ok = run_job(f"Switching to {theme.THEMES[key]['title']}", lambda: theme.apply(key, background=True))
            return self._send(200 if ok else 409, {"started": ok})
        if u.path == "/api/style":
            style = self._json()["style"]
            def job():
                theme.write(theme.STYLE_STATE, style)
                out = theme.render_wallpaper(current_theme(), theme.style_for(current_theme())); theme.set_wallpaper(out)
                print(f"  ✓ Wallpaper: {os.path.basename(out)}")
                theme.reshade()
            return self._send(200, {"started": run_job("Changing wallpaper", job)})
        if u.path == "/api/custom":
            name = re.sub(r"[^\w.\-]+", "_", urllib.parse.unquote(self.headers.get("X-Name", "wallpaper.jpg")))
            n = int(self.headers.get("Content-Length", 0)); data = self.rfile.read(n)
            d = os.path.join(HOME, "Pictures", "Wallpapers", "custom"); os.makedirs(d, exist_ok=True)
            p = os.path.join(d, name); open(p, "wb").write(data)
            theme.write(theme.STYLE_STATE, "custom:" + p); theme.set_wallpaper(p)
            threading.Thread(target=theme.reshade, daemon=True).start()
            return self._send(200, {"path": p})
        if u.path == "/api/bar":
            import bar
            b = self._json()
            cfg = dict(bar.DEFAULT) if b.get("reset") else (b.get("cfg") or {})
            tint = theme.Tint(theme.THEMES[current_theme()]).text
            if b.get("reset"):
                bar.save(dict(bar.DEFAULT))
            old = bar.load()
            def job():
                bar.apply(cfg, tint)
                new = bar.load()
                if new.get("style") != old.get("style"):
                    print("  ✓ " + ("Shell style: a frame round the screen and a sidebar" if new.get("style") == "shell" else "Mac style: top bar and dock"))
                # glass tint is baked into the widget skins; the desktop style moves them (the shell's sidebar)
                if new.get("glass") != old.get("glass") or new.get("style") != old.get("style"):
                    key = current_theme()
                    print("  ✓ " + theme.do_rainmeter(theme.Tint(theme.THEMES[key]), key, True) + " updated")
            return self._send(200, {"started": run_job("Updating the bar and dock", job)})
        if u.path == "/api/artwork":
            b = self._json(); art = b.get("id", "")
            fx = artfx_mod().clean_fx(b["fx"]) if b.get("fx") else None
            match = b.get("match")
            title = "Setting the picture and its theme" if (match if match is not None else artfx_mod().load_state().get("match", True)) else "Setting artwork"
            return self._send(200, {"started": run_job(title, lambda: use_artwork(art, fx, match))})
        if u.path == "/api/art-theme":
            p = self._json(); art, v = p.get("id", ""), int(p.get("variant", 0) or 0)
            return self._send(200, {"started": run_job("Making a theme from the picture", lambda: art_theme(art, v))})
        if u.path == "/api/usecustom":
            p = self._json()["path"]
            if os.path.dirname(os.path.abspath(p)) == os.path.join(HOME, "Pictures", "Wallpapers", "custom") and os.path.exists(p):
                theme.write(theme.STYLE_STATE, "custom:" + p); theme.set_wallpaper(p)
                threading.Thread(target=theme.reshade, daemon=True).start()
                return self._send(200, {"ok": True})
            return self._send(403, {"error": "forbidden"})
        if u.path == "/api/setup":
            import setup_steps
            body = self._json()
            return self._send(200, {"started": run_job("Setting up Espresso", lambda: setup_steps.run(body["selected"], body.get("opts", {})))})
        if u.path == "/api/widgets":
            body = self._json()
            return self._send(200, {"started": run_job("Updating widgets", lambda: widget_action(body))})
        if u.path == "/api/usertheme":
            b = self._json()
            name = (b.get("title") or "My theme").strip()[:28]
            key = b.get("key") or ("my-" + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "theme"))
            if not key.startswith("my-"):
                return self._send(403, {"error": "built-in themes can't be changed"})
            mine = user_themes()
            mine[key] = {"title": name, "emoji": "", "hue": float(b["hue"]), "sat": round(float(b["sat"]), 2),
                         "hue2": float(b["hue2"]), "wall": b.get("wall", "mesh"), "blurb": b.get("blurb") or "Your own theme"}
            save_user_themes(mine); forget_renders(key)
            return self._send(200, {"key": key})
        if u.path == "/api/usertheme-delete":
            key = self._json().get("key", "")
            mine = user_themes()
            if key.startswith("my-") and key in mine:
                mine.pop(key); save_user_themes(mine); forget_renders(key)
                if current_theme() == key:
                    run_job("Switching to Espresso", lambda: theme.apply("espresso", background=True))
            return self._send(200, {"ok": True})
        if u.path == "/api/schedule":
            b = self._json(); cfg = schedule_cfg()
            for k in ("on", "day", "night", "day_at", "night_at"):
                if k in b: cfg[k] = b[k]
            cfg["done"] = time.strftime("%Y-%m-%d") + ":" + schedule_period(cfg) if not b.get("apply") else ""
            os.makedirs(os.path.dirname(SCHEDULE), exist_ok=True)
            json.dump(cfg, open(SCHEDULE, "w", encoding="utf-8"))
            return self._send(200, {"ok": True, "period": schedule_period(cfg)})
        if u.path == "/api/rotate":
            cfg = rotate_cfg(); cfg["every"] = self._json().get("every", "off"); cfg["last"] = time.time()
            save_rotate(cfg)
            return self._send(200, {"ok": True})
        if u.path == "/api/rotate-now":
            return self._send(200, {"started": run_job("Next wallpaper", lambda: rotate(force=True))})
        if u.path == "/api/export-layouts":
            mine = wsettings().get("custom_layouts", {})
            out = os.path.join(HOME, "Downloads", "espresso-layouts.json")
            json.dump({"espresso_layouts": 1, "layouts": mine}, open(out, "w", encoding="utf-8"), indent=2)
            subprocess.Popen(["explorer.exe", "/select,", out])
            return self._send(200, {"path": out, "count": len(mine)})
        if u.path == "/api/import-layouts":
            body = self._json()
            return self._send(200, {"started": run_job("Importing layouts", lambda: widget_action({"action": "import", "layouts": body.get("layouts", {})}))})
        if u.path == "/api/export8k":
            return self._send(200, {"started": run_job("Rendering an 8K wallpaper", export_8k)})
        if u.path == "/api/shelves":
            cfg = self._json()
            return self._send(200, {"started": run_job("Rebuilding desktop panels", lambda: save_shelves(cfg))})
        self._send(404, {"error": "not found"})

WIDGETS = os.path.join(HOME, ".config", "espresso", "widgets.json")

def wsettings():
    try:
        return json.load(open(WIDGETS, encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def layout_preview(g, eff):
    """Widget rectangles for a layout, as fractions of the screen (drawn as a mini desktop in the UI)."""
    sw, sh = 1600, 900
    lw, lh = {"card": (g.RIGHT_W, 440), "line": (900, 96), "stage": (880, 460), "side": (440, 440)}.get(eff["lyrics"], (g.RIGHT_W, 420))
    sizes = {"clock": g.CLOCK_SIZE[eff["clock"]], "system": g.SYSTEM_SIZE[eff["system"]], "lyrics": (lw, lh),
             "weather": g.WEATHER_SIZE[eff["weather"]], "month": g.MONTH_SIZE[eff["month"]],
             "music": g.MUSIC_SIZE[eff["music"]], "photo": g.PHOTO_SIZE[eff["photo"]]}
    shelf = {"compact": (g.CARD_W, 560), "row": (g.ROW_COLS * g.CELL + 28, 300)}.get(eff["shelves"], (g.LABEL_COLS * g.LABEL_CELL + 28, 640))
    pos = g.arrange(eff, sw, sh, sizes)
    out = []
    for wdg, (w, h) in list(sizes.items()) + [("shelves", shelf)]:
        if not eff["show"].get(wdg):
            continue
        x, y = pos[wdg]
        x = (sw - w) / 2 if x == "c" else x
        out.append({"w": wdg, "v": eff[wdg], "x": x / sw, "y": y / sh, "W": w / sw, "H": min(h, sh - y) / sh})
    return out

def widget_state():
    g = gen_mod(); s = wsettings(); eff = g.effective()
    custom = s.get("custom_layouts", {})
    def card(key, L, mine):
        e = {k: (dict(v) if isinstance(v, dict) else v) for k, v in L.items()}
        return {"key": key, "title": L.get("title", key), "blurb": L.get("blurb", ""), "custom": mine,
                "preview": layout_preview(g, e), "arrange": L["arrange"]}
    layouts = [card(k, L, False) for k, L in g.LAYOUTS.items()] + [card(k, L, True) for k, L in custom.items()]
    base = custom.get(s.get("layout")) or g.LAYOUTS.get(g.LAYOUT_ALIASES.get(s.get("layout", "espresso"), s.get("layout", "espresso"))) or g.LAYOUTS["espresso"]
    modified = any(eff[w] != base.get(w, eff[w]) for w in g.VERSIONS) or any(eff["show"].get(w) != base["show"].get(w, eff["show"].get(w)) for w in g.VERSIONS)
    lay = g.LAYOUT_ALIASES.get(s.get("layout", "espresso"), s.get("layout", "espresso"))
    return {"layout": lay, "photo_folder": (s.get("photo") or {}).get("folder") or os.path.join(HOME, "Pictures"), "modified": modified, "effective": eff, "layouts": layouts,
            "versions": {w: [{"key": k, "title": a, "blurb": b} for k, (a, b) in vs.items()] for w, vs in g.VERSIONS.items()}}

def widget_action(body):
    """One change from the Widgets or Layouts page, then rebuild the widgets."""
    g = gen_mod(); s = wsettings(); a = body.get("action")
    if a == "layout":
        if body["name"] not in g.LAYOUTS and body["name"] not in g.LAYOUT_ALIASES and body["name"] not in s.get("custom_layouts", {}):
            print("  · Unknown layout"); return
        keep = {k: s[k] for k in ("custom_layouts", "photo") if k in s}
        s = {**keep, "layout": body["name"], "lyrics": {"header": (s.get("lyrics") or {}).get("header", True)}}
    elif a == "set":
        if body.get("style") not in g.VERSIONS.get(body.get("widget"), {}):
            print("  · Unknown widget style"); return
        s.setdefault(body["widget"], {})["style"] = body["style"]
    elif a == "show":
        s.setdefault("show", {})[body["widget"]] = bool(body["on"])
    elif a == "header":
        s.setdefault("lyrics", {})["header"] = bool(body["on"])
    elif a == "photofolder":
        f = (body.get("folder") or "").strip().strip('"')
        if f and not os.path.isdir(f):
            print("  · That folder doesn't exist"); return
        s.setdefault("photo", {})["folder"] = f
    elif a == "save":
        eff = g.effective(); name = (body.get("name") or "My layout").strip()[:40]
        key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "custom"
        s.setdefault("custom_layouts", {})[key] = {"title": name, "blurb": "Your own layout", "arrange": eff["arrange"],
                                                   **{w: eff[w] for w in g.VERSIONS}, "show": eff["show"]}
        s = {"custom_layouts": s["custom_layouts"], "layout": key, "lyrics": {"header": eff["header"]},
             **({"photo": s["photo"]} if s.get("photo") else {})}
    elif a == "delete":
        s.get("custom_layouts", {}).pop(body["name"], None)
        if s.get("layout") == body["name"]:
            s["layout"] = "espresso"
    elif a == "arrange":
        s["arrange"] = body["arrange"]
    elif a == "import":
        n = 0
        for k, L in (body.get("layouts") or {}).items():
            if isinstance(L, dict) and L.get("arrange") and isinstance(L.get("show"), dict):
                key = re.sub(r"[^a-z0-9]+", "-", str(k).lower()).strip("-")[:40] or "imported"
                s.setdefault("custom_layouts", {})[key] = {**L, "title": str(L.get("title", key))[:40]}
                n += 1
        print(f"  ✓ Imported {n} layout" + ("s" if n != 1 else ""))
    os.makedirs(os.path.dirname(WIDGETS), exist_ok=True)
    json.dump(s, open(WIDGETS, "w", encoding="utf-8"), indent=2)
    key = current_theme()
    print("  ✓ " + theme.do_rainmeter(theme.Tint(theme.THEMES[key]), key, True) + " updated")

def user_themes():
    try:
        return json.load(open(theme.USER_THEMES, encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def save_user_themes(mine):
    os.makedirs(os.path.dirname(theme.USER_THEMES), exist_ok=True)
    json.dump(mine, open(theme.USER_THEMES, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    theme.load_user_themes()

def forget_renders(key):
    """A changed theme must not reuse wallpapers drawn in its old colours."""
    for p in glob.glob(os.path.join(HOME, "Pictures", "Wallpapers", "Espresso", f"{key}-*")) + glob.glob(os.path.join(CACHE, f"v2-{key}-*")):
        try: os.remove(p)
        except OSError: pass

ROTATE = os.path.join(HOME, ".config", "espresso", "rotate.json")

def rotate_cfg():
    try:
        return json.load(open(ROTATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def save_rotate(cfg):
    os.makedirs(os.path.dirname(ROTATE), exist_ok=True)
    json.dump(cfg, open(ROTATE, "w", encoding="utf-8"))

def showing_picture():
    """A picture you chose is on screen (your own, or an artwork, alone or as its theme's wallpaper):
    rotation leaves it alone."""
    s = theme.current_style()
    return s.startswith(("custom:", "art:")) or (s == "auto" and theme.THEMES[current_theme()].get("wall", "").startswith("art:"))

def rotate(force=False):
    """Wallpaper rotation: the next generated style in the current theme's colours, hourly or daily."""
    cfg = rotate_cfg(); every = cfg.get("every", "off")
    if not force and (every == "off" or showing_picture()):
        return
    gap = {"hour": 3600, "day": 86400}.get(every, 86400)
    if not force and time.time() - cfg.get("last", 0) < gap:
        return
    wm = walls_mod(); styles = [k for k in wm.STYLES if k not in getattr(wm, "HIDDEN", ())]
    i = (cfg.get("i", -1) + 1) % len(styles)
    key = current_theme(); w, h = theme.screen_size()
    out = wm.save_for(key, theme.THEMES[key], styles[i], w, h)
    theme.set_wallpaper(out, lock=False)
    cfg.update(i=i, last=time.time()); save_rotate(cfg)
    theme.reshade(key)
    print(f"  ✓ {wm.STYLES[styles[i]][0]}")

SCHEDULE = os.path.join(HOME, ".config", "espresso", "schedule.json")

def schedule_cfg():
    cfg = {"on": False, "day": "sonoma", "night": "midnight", "day_at": "07:00", "night_at": "19:00"}
    try:
        cfg.update(json.load(open(SCHEDULE, encoding="utf-8")))
    except (OSError, ValueError):
        pass
    for k in ("day", "night"):              # themes merged in 2.4 -> their successor
        cfg[k] = theme.resolve(cfg[k])
    return cfg

def schedule_period(cfg, now=None):
    t = time.localtime(now or time.time()); m = t.tm_hour * 60 + t.tm_min
    mins = lambda s: int(s[:2]) * 60 + int(s[3:5])
    d, n = mins(cfg["day_at"]), mins(cfg["night_at"])
    is_day = d <= m < n if d < n else not (n <= m < d)
    return "day" if is_day else "night"

def schedule_tick():
    """Day & night: switch theme once when the period changes (a manual switch in between is respected)."""
    cfg = schedule_cfg()
    if not cfg.get("on"):
        return
    period = schedule_period(cfg)
    stamp = time.strftime("%Y-%m-%d") + ":" + period
    if cfg.get("done") == stamp:
        return
    key = theme.resolve(cfg[period])
    cfg["done"] = stamp
    json.dump(cfg, open(SCHEDULE, "w", encoding="utf-8"))
    if key in theme.THEMES and key != current_theme():
        exe = [sys.executable] + ([] if getattr(sys, "frozen", False) else [os.path.abspath(__file__)])
        subprocess.Popen(exe + ["--theme", key], creationflags=NO_WINDOW)

def rotate_loop():
    while True:
        for fn in (schedule_tick, rotate):
            try:
                fn()
            except Exception:
                pass
        time.sleep(60)

def export_8k():
    key = current_theme(); st = theme.style_for(key)
    if st.startswith("custom:") or st in ("waves", "aurora", "minimal"):
        st = theme.THEMES[key].get("wall", "dunes")
    out = walls_mod().save_for(key, theme.THEMES[key], st, 7680, 4320)
    print(f"  ✓ Saved {os.path.basename(out)}")
    subprocess.Popen(["explorer.exe", "/select,", out])

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

def daemon(script):
    p = os.path.join(LOCAL, "Espresso", script)
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing: run Setup first")
    theme.run_inprocess(theme.read(p), [p])

HWND_FILE = os.path.join(INSTALL, "studio.hwnd")

def _studio_windows(pid):
    """Top-level windows titled 'Espresso' that belong to process pid."""
    u = ctypes.windll.user32
    found = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        p = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid:
            buf = ctypes.create_unicode_buffer(64); u.GetWindowTextW(h, buf, 64)
            if buf.value == "Espresso":
                found.append(h)
        return True
    u.EnumWindows(cb, 0)
    return found

def focus_running_studio():
    """True when another Studio window exists and was brought to the front."""
    u = ctypes.windll.user32
    try:
        h = int(open(HWND_FILE).read().strip())
    except (OSError, ValueError):
        return False
    p = wintypes.DWORD(); u.GetWindowThreadProcessId(wintypes.HWND(h), ctypes.byref(p))
    if not u.IsWindow(wintypes.HWND(h)) or not p.value or p.value == os.getpid():
        return False
    buf = ctypes.create_unicode_buffer(64); u.GetWindowTextW(wintypes.HWND(h), buf, 64)
    if buf.value != "Espresso":
        return False
    u.ShowWindow(wintypes.HWND(h), 9)                 # SW_RESTORE: un-minimise (and un-hide)
    u.SetForegroundWindow(wintypes.HWND(h))
    return True

STUDIO_HWND = [None]

def remember_window():
    for _ in range(40):
        ws = _studio_windows(os.getpid())
        if ws:
            STUDIO_HWND[0] = ws[0]
            try:
                os.makedirs(INSTALL, exist_ok=True); open(HWND_FILE, "w").write(str(ws[0]))
            except OSError:
                pass
            return
        time.sleep(0.25)

def fix_page_position(*_):
    """After a minimise, WinForms leaves the page at Windows' off-screen 'minimised' spot (-32000), so the restored
    window shows only its dark background. Put the page back over the window's client area."""
    h = STUDIO_HWND[0]
    if not h:
        return
    u = ctypes.WinDLL("user32")
    u.GetWindow.restype = wintypes.HWND
    u.GetWindow.argtypes = [wintypes.HWND, ctypes.c_uint]
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    for wait in (0.05, 0.3, 1.0):           # WinForms lays out a moment after the restore
        time.sleep(wait)
        if u.IsIconic(wintypes.HWND(h)):
            return
        child = u.GetWindow(wintypes.HWND(h), 5)          # GW_CHILD: the WebView2 control
        if not child:
            return
        cr, wr = wintypes.RECT(), wintypes.RECT()
        ctypes.windll.user32.GetClientRect(wintypes.HWND(h), ctypes.byref(cr))
        org = wintypes.POINT(0, 0); ctypes.windll.user32.ClientToScreen(wintypes.HWND(h), ctypes.byref(org))
        ctypes.windll.user32.GetWindowRect(child, ctypes.byref(wr))
        if (wr.left, wr.top, wr.right - wr.left, wr.bottom - wr.top) != (org.x, org.y, cr.right, cr.bottom):
            u.SetWindowPos(child, None, 0, 0, cr.right, cr.bottom, 0x0014)   # NOZORDER | NOACTIVATE

def heal_autostart(restart_helpers=False):
    """Quietly put back missing startup entries for people who already ran Setup (never asks, never admin), and
    restart any background helper (music, top bar, lighting) that should be running but isn't."""
    try:
        import setup_steps
        if os.path.exists(setup_steps.DONE):
            setup_steps.ensure_autostart()
        if not restart_helpers:   # only Studio does this: helpers starting together would each start the others
            return
        running = " ".join(cmd for _, cmd in _espresso_procs())
        for name, cmd in setup_steps.autostart_entries().items():
            flag = next((f for f in ("--media", "--topbar", "--rgb") if cmd.endswith(f)), None)
            if flag and flag not in running:
                theme.spawn(cmd)
                print(f"  restarted the {flag[2:]} helper")
    except Exception:
        pass

_HELPER_LOCK = []   # held for the life of a helper process

def _quiet(fn, *a):
    try:
        fn(*a)
    except BaseException:
        pass

def main():
    args = sys.argv[1:]
    if args[:1] == ["--startup"]:                 # the logon task: start everything, then get out of the way
        import setup_steps
        return setup_steps.launch_all()
    if args[:1] != ["--theme"] and getattr(sys, "frozen", False):   # only the installed app repairs startup:
        threading.Thread(target=heal_autostart, args=(not args,), daemon=True).start()   # a dev run would point it at the scripts
    if args[:1] in (["--media"], ["--topbar"], ["--rgb"]):     # one of each helper, however many times it's started
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = wintypes.HANDLE
        _HELPER_LOCK.append(k32.CreateMutexW(None, False, "Local\\Espresso" + args[0]))
        if ctypes.get_last_error() == 183:                         # ERROR_ALREADY_EXISTS: one is running
            return
    if args[:1] == ["--rgb"]:
        return daemon("espresso_rgb.py")
    if args[:1] == ["--topbar"]:
        return daemon("topbar_toggle.py")
    if args[:1] == ["--media"]:
        threading.Thread(target=rotate_loop, daemon=True).start()   # the media helper runs all day: it hosts rotation
        for flag, script in (("--topbar", "topbar_toggle.py"),):   # ...and the top bar (lighting stays apart: iCUE)
            if os.path.exists(os.path.join(LOCAL, "Espresso", script)):
                k32 = ctypes.WinDLL("kernel32", use_last_error=True); k32.CreateMutexW.restype = wintypes.HANDLE
                lock = k32.CreateMutexW(None, False, "Local\\Espresso" + flag)
                if ctypes.get_last_error() != 183:          # not already running on its own
                    _HELPER_LOCK.append(lock)
                    threading.Thread(target=lambda s=script: _quiet(daemon, s), daemon=True).start()
        import media
        return media.main()
    if args[:1] == ["--theme"]:
        key = (args[1] if len(args) > 1 else "list").lower().replace("Ã©", "e")
        if key == "list":
            return print("\n".join(k for k in theme.THEMES if not k.startswith("_")))
        return theme.apply(key)
    if focus_running_studio():                    # already open (maybe minimised): bring that window back
        return
    threading.Thread(target=prewarm, daemon=True).start()
    port = free_port()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    PORT[0] = port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/?t={TOKEN}"
    try:
        import webview
        win = webview.create_window("Espresso", url, width=1240, height=840, min_size=(900, 640), background_color="#120C09")
        win.events.restored += fix_page_position
        win.events.maximized += fix_page_position
        win.events.shown += lambda: threading.Thread(target=fix_page_position, daemon=True).start()
        webview.start(remember_window, gui="edgechromium", private_mode=False,
                      storage_path=os.path.join(LOCAL, "Espresso", "webview"))
    except Exception:
        webbrowser.open(url)                          # fallback: default browser
        while True:
            time.sleep(5)
            if time.time() - LAST_PING[0] > 25 and not JOB["busy"]:
                break
    while JOB["busy"]:                                # let a running job finish
        time.sleep(1)
    srv.shutdown()



if __name__ == "__main__":
    main()
