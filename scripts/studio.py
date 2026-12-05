"""Espresso Studio: a small local app to switch themes, wallpapers and edit the desktop app panels.

Runs a tiny server on 127.0.0.1 (never the network) and opens it as an Edge app window.
Closes itself a few seconds after the window is closed.

    python studio.py            # or the packaged "Espresso Studio.exe"
"""
# stdlib modules used by theme.py are imported here so a frozen exe bundles them
import base64, colorsys, contextlib, glob, hashlib, http.server, io, json, os, re, shutil, socket
import subprocess, sys, tempfile, threading, time, urllib.parse, webbrowser, winreg, ctypes  # noqa: F401
from ctypes import wintypes  # noqa: F401

HOME = os.path.expanduser("~")
LOCAL = os.environ["LOCALAPPDATA"]
CACHE = os.path.join(LOCAL, "Espresso", "studio-cache")
NO_WINDOW = 0x08000000

APP_VERSION = "1.4.0"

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
    return theme.read(theme.STATE).strip() if os.path.exists(theme.STATE) else "espresso"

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
        except Exception as e:
            JOB["log"].append(f"Error: {e}")
        finally:
            JOB["busy"] = False
    threading.Thread(target=worker, daemon=True).start()
    return True

def thumb(key, style, w=520):
    os.makedirs(CACHE, exist_ok=True)
    out = os.path.join(CACHE, f"{key}-{style}-{w}.jpg")
    if not os.path.exists(out):
        from PIL import Image
        src = theme.render_wallpaper(key, style)
        im = Image.open(src).convert("RGB"); im.thumbnail((w, w))
        im.save(out, quality=82)
    return out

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
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False).encode()
        if isinstance(body, str): body = body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)

    def _file(self, path, ctype):
        if not path or not os.path.exists(path): return self._send(404, {"error": "not found"})
        self._send(200, open(path, "rb").read(), ctype)

    def _json(self):
        n = int(self.headers.get("Content-Length", 0)); return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = dict(urllib.parse.parse_qsl(u.query))
        LAST_PING[0] = time.time()
        if u.path == "/":
            return self._send(200, HTML, "text/html; charset=utf-8")
        if u.path == "/api/ping":
            return self._send(200, {"ok": True})
        if u.path == "/api/state":
            cur = current_theme(); T = theme.Tint(theme.THEMES[cur])
            themes = [{"key": k, "title": t["title"], "emoji": t["emoji"], "blurb": t["blurb"],
                       "accent": "#" + theme.Tint(t).hex6("C8A27A")} for k, t in theme.THEMES.items() if not k.startswith("_")]
            customs = sorted(glob.glob(os.path.join(HOME, "Pictures", "Wallpapers", "custom", "*")))
            shelves = json.load(open(SHELVES, encoding="utf-8")) if os.path.exists(SHELVES) else {"name": "", "groups": []}
            return self._send(200, {"themes": themes, "current": cur, "style": theme.current_style(), "styles": STYLES,
                                    "accent": "#" + T.hex6("C8A27A"), "deep": "#" + T.hex6("120C09"), "panel": "#" + T.hex6("1A120E"),
                                    "line": "#" + T.hex6("3B271B"), "cream": "#" + T.hex6("EADBC8"),
                                    "customs": customs, "shelves": shelves, "job": JOB})
        if u.path == "/api/widgets":
            return self._send(200, widget_state())
        if u.path == "/api/setup":
            import setup_steps
            done = json.load(open(setup_steps.DONE)) if os.path.exists(setup_steps.DONE) else {}
            return self._send(200, {"steps": [{"id": i, "title": a, "desc": b, "default": c, "admin": d, "done": i in done}
                                              for i, a, b, c, d, _ in setup_steps.STEPS], "installed": bool(done)})
        if u.path == "/api/job":
            return self._send(200, JOB)
        if u.path == "/api/apps":
            return self._send(200, discover_apps())
        if u.path == "/thumb":
            try: return self._file(thumb(q["theme"], q.get("style", "waves")), "image/jpeg")
            except Exception as e: return self._send(500, {"error": str(e)})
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

    def do_POST(self):
        u = urllib.parse.urlparse(self.path); LAST_PING[0] = time.time()
        if u.path == "/api/theme":
            key = self._json()["key"]
            ok = run_job(f"Switching to {theme.THEMES[key]['title']}", lambda: theme.apply(key))
            return self._send(200 if ok else 409, {"started": ok})
        if u.path == "/api/style":
            style = self._json()["style"]
            def job():
                theme.write(theme.STYLE_STATE, style)
                out = theme.render_wallpaper(current_theme(), style); theme.set_wallpaper(out)
                print(f"  âœ“ Wallpaper: {os.path.basename(out)}")
            return self._send(200, {"started": run_job("Changing wallpaper", job)})
        if u.path == "/api/custom":
            name = re.sub(r"[^\w.\-]+", "_", urllib.parse.unquote(self.headers.get("X-Name", "wallpaper.jpg")))
            n = int(self.headers.get("Content-Length", 0)); data = self.rfile.read(n)
            d = os.path.join(HOME, "Pictures", "Wallpapers", "custom"); os.makedirs(d, exist_ok=True)
            p = os.path.join(d, name); open(p, "wb").write(data)
            theme.write(theme.STYLE_STATE, "custom:" + p); theme.set_wallpaper(p)
            return self._send(200, {"path": p})
        if u.path == "/api/usecustom":
            p = self._json()["path"]
            if os.path.dirname(os.path.abspath(p)) == os.path.join(HOME, "Pictures", "Wallpapers", "custom") and os.path.exists(p):
                theme.write(theme.STYLE_STATE, "custom:" + p); theme.set_wallpaper(p)
                return self._send(200, {"ok": True})
            return self._send(403, {"error": "forbidden"})
        if u.path == "/api/setup":
            import setup_steps
            body = self._json()
            return self._send(200, {"started": run_job("Setting up Espresso", lambda: setup_steps.run(body["selected"], body.get("opts", {})))})
        if u.path == "/api/widgets":
            cfg = self._json()
            return self._send(200, {"started": run_job("Updating widgets", lambda: save_widgets(cfg))})
        if u.path == "/api/shelves":
            cfg = self._json()
            return self._send(200, {"started": run_job("Rebuilding desktop panels", lambda: save_shelves(cfg))})
        self._send(404, {"error": "not found"})

WIDGETS = os.path.join(HOME, ".config", "espresso", "widgets.json")
WIDGET_DEFAULTS = {"lyrics": {"style": "float", "header": True}}

def widget_state():
    """Settings for each desktop widget, plus which ones are switched on (from Rainmeter.ini)."""
    cfg = json.load(open(WIDGETS, encoding="utf-8")) if os.path.exists(WIDGETS) else {}
    for k, v in WIDGET_DEFAULTS.items():
        cfg[k] = {**v, **cfg.get(k, {})}
    skins = os.path.join(theme.documents(), "Rainmeter", "Skins", "Espresso")
    names = sorted(d for d in os.listdir(skins) if not d.startswith("@")) if os.path.isdir(skins) else []
    ini = os.path.join(os.environ["APPDATA"], "Rainmeter", "Rainmeter.ini")
    text = open(ini, encoding="utf-16", errors="ignore").read() if os.path.exists(ini) else ""
    on = {}
    for n in names:
        m = re.search(r"\[Espresso\\" + re.escape(n) + r"\][^\[]*?Active=(\d)", text)
        on[n] = bool(m and m.group(1) != "0")
    cfg["enabled"] = on
    return cfg

def save_widgets(cfg):
    on = cfg.pop("enabled", {})
    was = widget_state()["enabled"]
    os.makedirs(os.path.dirname(WIDGETS), exist_ok=True)
    json.dump({k: cfg[k] for k in WIDGET_DEFAULTS if k in cfg}, open(WIDGETS, "w", encoding="utf-8"), indent=2)
    key = current_theme()
    print("  âœ“ " + theme.do_rainmeter(theme.Tint(theme.THEMES[key]), key, True) + " rebuilt")
    rm = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Rainmeter", "Rainmeter.exe")
    bangs = "".join(f'[!ActivateConfig "Espresso\\{n}" "{n}.ini"]' if a else f'[!DeactivateConfig "Espresso\\{n}"]'
                    for n, a in on.items() if a != was.get(n))
    if bangs:   # one command for all the changes, and only what changed
        time.sleep(1.5)
        subprocess.run([rm, bangs], creationflags=NO_WINDOW, timeout=20)
    print("  âœ“ " + (", ".join(n for n, a in on.items() if a) or "no widgets") + " shown")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

def daemon(script):
    p = os.path.join(LOCAL, "Espresso", script)
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing: run Setup first")
    theme.run_inprocess(theme.read(p), [p])

def heal_autostart():
    """Quietly put back missing startup entries for people who already ran Setup (never asks, never admin)."""
    try:
        import setup_steps
        if os.path.exists(setup_steps.DONE):
            setup_steps.ensure_autostart()
    except Exception:
        pass

def main():
    args = sys.argv[1:]
    if args[:1] != ["--theme"]:
        threading.Thread(target=heal_autostart, daemon=True).start()
    if args[:1] == ["--rgb"]:
        return daemon("espresso_rgb.py")
    if args[:1] == ["--topbar"]:
        return daemon("topbar_toggle.py")
    if args[:1] == ["--media"]:
        import media
        return media.main()
    if args[:1] == ["--theme"]:
        key = (args[1] if len(args) > 1 else "list").lower().replace("Ã©", "e")
        if key == "list":
            return print("\n".join(k for k in theme.THEMES if not k.startswith("_")))
        return theme.apply(key)
    port = free_port()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/"
    try:
        import webview
        webview.create_window("Espresso", url, width=1240, height=840, min_size=(900, 640), background_color="#120C09")
        webview.start(gui="edgechromium", private_mode=False,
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

HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Espresso Studio</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--accent:#C8A27A;--deep:#120C09;--panel:#1A120E;--line:#3B271B;--cream:#EADBC8;--muted:#9a8270}
*{box-sizing:border-box}html,body{margin:0;height:100%}
body{font:14px/1.45 "Segoe UI Variable Text","Segoe UI",sans-serif;color:var(--cream);background:var(--deep);
 background-image:radial-gradient(1200px 700px at 85% -10%,color-mix(in srgb,var(--accent) 22%,transparent),transparent 60%);
 -webkit-font-smoothing:antialiased;overflow:hidden}
header{display:flex;align-items:center;gap:18px;padding:18px 26px 6px}
h1{font:600 20px "Segoe UI Variable Display","Segoe UI";margin:0;letter-spacing:.2px}
h1 span{color:var(--accent)}
nav{display:flex;gap:6px;margin-left:auto;background:color-mix(in srgb,var(--panel) 80%,transparent);padding:4px;border-radius:12px;
 box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--cream) 10%,transparent)}
nav button{all:unset;cursor:pointer;padding:7px 16px;border-radius:9px;color:color-mix(in srgb,var(--cream) 75%,transparent);transition:.15s}
nav button:hover{color:var(--cream)}nav button.on{background:var(--accent);color:var(--deep);font-weight:600}
main{height:calc(100% - 64px);overflow:auto;padding:14px 26px 30px}
.sec{display:none}.sec.on{display:block;animation:in .25s cubic-bezier(.16,1,.3,1)}
@keyframes in{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
h2{font:600 15px "Segoe UI Variable Display";margin:8px 0 12px;color:color-mix(in srgb,var(--cream) 85%,transparent)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px}
.card{position:relative;border-radius:16px;overflow:hidden;cursor:pointer;background:var(--panel);
 box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--cream) 10%,transparent),0 10px 30px -12px #000a;transition:transform .25s cubic-bezier(.16,1,.3,1),box-shadow .2s}
.card:hover{transform:translateY(-3px)}
.card.on{box-shadow:inset 0 0 0 2px var(--accent),0 12px 34px -10px #000c}
.card img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover;background:#0008}
.card .meta{padding:10px 14px 12px;display:flex;align-items:center;gap:10px}
.dot{width:12px;height:12px;border-radius:50%;flex:none;box-shadow:0 0 10px currentColor}
.card b{font-weight:600}.card small{display:block;color:var(--muted);font-size:12px}
.badge{position:absolute;top:10px;right:10px;background:var(--accent);color:var(--deep);font-weight:700;font-size:11px;padding:3px 9px;border-radius:99px}
.btn{all:unset;cursor:pointer;padding:8px 16px;border-radius:10px;background:var(--accent);color:var(--deep);font-weight:600;transition:.15s}
.btn:hover{filter:brightness(1.08)}.btn.ghost{background:transparent;color:var(--cream);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--cream) 22%,transparent)}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:6px 0 16px}
.shelves{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:16px}
.shelf{background:color-mix(in srgb,var(--panel) 85%,transparent);border-radius:16px;padding:12px;min-height:140px;
 box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--cream) 10%,transparent)}
.shelf.drop{box-shadow:inset 0 0 0 2px var(--accent)}
.shelf .head{display:flex;gap:8px;align-items:center;margin-bottom:8px}
.shelf .head input{all:unset;font:600 15px "Segoe UI Variable Display";flex:1;padding:4px 6px;border-radius:6px}
.shelf .head input:focus{background:#0004}
.items{display:grid;grid-template-columns:repeat(auto-fill,minmax(82px,1fr));gap:6px}
.it{position:relative;text-align:center;padding:8px 4px;border-radius:12px;cursor:grab;transition:background .15s}
.it:hover{background:color-mix(in srgb,var(--accent) 14%,transparent)}
.it img{width:42px;height:42px;object-fit:contain;display:block;margin:0 auto 4px}
.it input{all:unset;width:100%;font-size:11.5px;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.it .x{position:absolute;top:2px;right:4px;opacity:0;cursor:pointer;font-size:13px;color:var(--muted)}.it:hover .x{opacity:1}
.x:hover{color:#e88}
.drawer{position:fixed;inset:0 0 0 auto;width:420px;background:color-mix(in srgb,var(--deep) 94%,transparent);backdrop-filter:blur(20px);
 box-shadow:-20px 0 50px #0009;transform:translateX(105%);transition:transform .35s cubic-bezier(.16,1,.3,1);padding:20px;display:flex;flex-direction:column;z-index:5}
.drawer.on{transform:none}
.drawer input[type=text],.field{all:unset;display:block;width:100%;box-sizing:border-box;padding:10px 12px;border-radius:10px;background:#0005;margin:8px 0;
 box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--cream) 12%,transparent)}
select.field{appearance:auto}
.list{overflow:auto;flex:1;margin-top:6px}
.app{display:flex;align-items:center;gap:10px;padding:7px 8px;border-radius:9px;cursor:pointer}
.app:hover{background:color-mix(in srgb,var(--accent) 14%,transparent)}.app img{width:24px;height:24px;object-fit:contain}
.toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%) translateY(140%);background:var(--panel);padding:12px 18px;border-radius:14px;
 min-width:380px;max-width:640px;box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--accent) 40%,transparent),0 16px 40px #000b;transition:transform .35s cubic-bezier(.16,1,.3,1);z-index:9}
.toast.on{transform:translateX(-50%)}
.toast pre{margin:6px 0 0;font:12px/1.5 "Cascadia Mono",Consolas,monospace;color:var(--muted);max-height:180px;overflow:auto;white-space:pre-wrap}
.spin{display:inline-block;width:12px;height:12px;border:2px solid var(--accent);border-right-color:transparent;border-radius:50%;animation:sp .8s linear infinite;vertical-align:-1px;margin-right:8px}
@keyframes sp{to{transform:rotate(360deg)}}
.hint{color:var(--muted);font-size:12.5px}
.stepc{display:flex;gap:12px;align-items:flex-start;padding:14px;border-radius:14px;background:color-mix(in srgb,var(--panel) 85%,transparent);
 box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--cream) 10%,transparent);cursor:pointer;transition:box-shadow .15s}
.stepc:has(input:checked){box-shadow:inset 0 0 0 1.5px var(--accent)}
.stepc input{accent-color:var(--accent);width:18px;height:18px;margin-top:2px}
.stepc small{display:block;color:var(--muted);font-size:12px}
.tag{font-size:10.5px;font-weight:700;padding:2px 7px;border-radius:99px;margin-left:6px;vertical-align:1px}
.tag.ok{background:color-mix(in srgb,var(--accent) 30%,transparent)}.tag.ad{background:#0006;color:var(--muted)}
.wsec{background:color-mix(in srgb,var(--panel) 85%,transparent);border-radius:16px;padding:16px 18px;margin-bottom:14px;
 box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--cream) 10%,transparent)}
.whead{display:flex;align-items:center;margin-bottom:12px}.whead h3{margin:0;flex:1;font:600 15px "Segoe UI Variable Display"}
.opts{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
.opt{border-radius:14px;overflow:hidden;cursor:pointer;background:#0004;box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--cream) 10%,transparent);transition:box-shadow .15s,transform .2s}
.opt:hover{transform:translateY(-2px)}.opt.on{box-shadow:inset 0 0 0 2px var(--accent)}
.opt .meta{padding:10px 12px}.opt small{display:block;color:var(--muted);font-size:12px;margin-top:2px}
.pv{height:150px;display:flex;flex-direction:column;justify-content:center;gap:5px;padding:0 18px;font:700 12px "Segoe UI Variable Display";overflow:hidden}
.pv s,.pv u,.pv em{text-decoration:none;font-style:normal}
.pv-float{background:radial-gradient(400px 200px at 70% 120%,#7a4a3a,#1a120e);color:#fff9;
 -webkit-mask-image:linear-gradient(transparent,#000 28%,#000 72%,transparent)}
.pv-float b{font-size:17px;color:#fff;font-weight:800}
.pv-card{margin:12px;border-radius:12px;height:126px;background:linear-gradient(#8a5a3a,#6c452c);color:#fff}
.pv-card em{font-size:10px;opacity:.85;margin-bottom:4px}.pv-card s{color:#fffa}.pv-card u{color:#000b}.pv-card b{font-size:13px}
.sw{display:inline-flex;align-items:center;gap:9px;cursor:pointer;font-size:13px;color:var(--cream)}
.sw input{display:none}.sw i{width:34px;height:20px;border-radius:99px;background:#0006;position:relative;transition:.2s;
 box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--cream) 18%,transparent)}
.sw i::after{content:"";position:absolute;left:3px;top:3px;width:14px;height:14px;border-radius:50%;background:var(--cream);transition:.2s}
.sw input:checked+i{background:var(--accent)}.sw input:checked+i::after{left:17px;background:var(--deep)}
.wlist{display:flex;flex-wrap:wrap;gap:10px 26px}
</style></head><body>
<header><h1>â˜• Espresso <span>Studio</span></h1>
<nav><button data-s="setup">Setup</button><button data-s="themes" class="on">Themes</button><button data-s="walls">Wallpapers</button><button data-s="widgets">Widgets</button><button data-s="desk">Desktop</button></nav></header>
<main>
<section id="setup" class="sec">
 <h2 style="font-size:22px;margin-top:4px">Welcome â˜• Let's make your PC look amazing.</h2>
 <p class="hint" style="margin:-4px 0 14px">Pick what you want and press Install. Already-done steps are skipped, so you can run this again any time.
 Windows will ask for permission twice (Explorer glass and widgets): click <b>Yes</b>. Can't see the prompt? Press <b>Alt + Tab</b>.</p>
 <div class="row"><input class="field" id="uname" placeholder="Your first name (for the desktop greeting, optional)" style="max-width:360px;margin:0">
 <label class="hint" style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="hideicons" checked> Hide desktop icons (your apps move into tidy panels)</label></div>
 <div class="grid" id="steps" style="grid-template-columns:repeat(auto-fill,minmax(300px,1fr))"></div>
 <div class="row" style="margin-top:18px"><button class="btn" id="install" style="padding:12px 26px;font-size:15px">Install</button><span class="hint" id="setupnote"></span></div>
</section>
<section id="themes" class="sec on"><h2>Pick a theme. Everything recolours: dock, accent, wallpaper, widgets, apps and RGB.</h2><div class="grid" id="tgrid"></div></section>
<section id="walls" class="sec">
 <h2>Generated for your current theme</h2><div class="grid" id="sgrid"></div>
 <h2 style="margin-top:26px">Your own pictures</h2>
 <div class="row"><label class="btn">ï¼‹ Add a picture<input type="file" id="up" accept="image/*" hidden></label><span class="hint">Custom pictures stay put when you switch themes. Pick a generated style to go back.</span></div>
 <div class="grid" id="cgrid"></div></section>
<section id="widgets" class="sec">
 <p class="hint" style="margin:0 0 16px">Choose how each desktop widget looks, or hide it. Changes apply straight away.</p>
 <div class="wsec"><div class="whead"><h3>Lyrics</h3><label class="sw"><input type="checkbox" data-w="Lyrics"><i></i>Show</label></div>
  <div class="opts" id="lystyles">
   <div class="opt" data-style="float"><div class="pv pv-float"><s>Where you and I had to say</s><s>goodbye</s><b>But since I survived</b><s>Wherever you go</s><s>that's where I'll follow</s></div>
    <div class="meta"><b>Floating</b><small>No background. The current line sits big in the middle; the rest fade out above and below.</small></div></div>
   <div class="opt" data-style="card"><div class="pv pv-card"><em>â™ª Die With A Smile</em><s>Where you and I</s><b>But since I survived</b><u>Wherever you go</u><u>that's where I'll follow</u></div>
    <div class="meta"><b>Card</b><small>Spotify's lyrics view: a card coloured from the album art.</small></div></div>
  </div>
  <label class="sw" style="margin-top:12px"><input type="checkbox" id="lyhead"><i></i>Show the song and artist</label></div>
 <div class="wsec"><div class="whead"><h3>Other widgets</h3></div><div class="wlist" id="wlist"></div>
  <p class="hint" style="margin:10px 0 0">Edit what's inside the app panels in the <b>Desktop</b> tab.</p></div>
</section>
<section id="desk" class="sec">
 <div class="row"><button class="btn" id="save">Save &amp; rebuild panels</button><button class="btn ghost" id="addg">ï¼‹ New panel</button>
 <span class="hint">Drag apps between panels Â· click a name to rename Â· Ã— removes (the app itself isn't touched)</span></div>
 <div class="shelves" id="shelves"></div></section>
</main>
<div class="drawer" id="drawer"><div class="row" style="margin:0"><b style="flex:1">Add apps to <span id="dtarget"></span></b><button class="btn ghost" id="dclose">Done</button></div>
 <input type="text" id="q" placeholder="Search installed appsâ€¦"><div class="list" id="alist"></div>
 <div class="hint" style="margin-top:8px">Not listed? Paste the full path to an .exe, .lnk or .url:</div>
 <input type="text" id="ppath" placeholder="C:\Games\MyGame\game.exe"><button class="btn" id="padd">Add by path</button></div>
<div class="toast" id="toast"><b id="ttitle"></b><pre id="tlog"></pre></div>
<script>
let S={},apps=null,target=0,shelves={groups:[]};
const $=s=>document.querySelector(s),el=(t,a={},...c)=>{const e=document.createElement(t);Object.assign(e,a);c.forEach(x=>e.append(x));return e};
const api=(p,b)=>fetch(p,b?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)}:{}).then(r=>r.json());
document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>{document.querySelectorAll("nav button,.sec").forEach(x=>x.classList.remove("on"));b.classList.add("on");$("#"+b.dataset.s).classList.add("on")});
setInterval(()=>fetch("/api/ping"),5000);
function paint(){const r=document.documentElement.style;["accent","deep","panel","line","cream"].forEach(k=>r.setProperty("--"+k,S[k]))}
async function load(){S=await api("/api/state");paint();shelves=JSON.parse(JSON.stringify(S.shelves));renderThemes();renderWalls();renderShelves()}
function renderThemes(){const g=$("#tgrid");g.innerHTML="";S.themes.forEach(t=>{const c=el("div",{className:"card"+(t.key==S.current?" on":"")},
 el("img",{src:`/thumb?theme=${t.key}&style=waves`,loading:"lazy"}),
 el("div",{className:"meta"},el("span",{className:"dot",style:`color:${t.accent};background:${t.accent}`}),el("div",{},el("b",{textContent:`${t.emoji}  ${t.title}`}),el("small",{textContent:t.blurb}))));
 if(t.key==S.current)c.append(el("span",{className:"badge",textContent:"ACTIVE"}));c.onclick=()=>job(api("/api/theme",{key:t.key}));g.append(c)})}
function renderWalls(){const g=$("#sgrid");g.innerHTML="";S.styles.forEach(s=>{const c=el("div",{className:"card"+(S.style==s?" on":"")},el("img",{src:`/thumb?theme=${S.current}&style=${s}`,loading:"lazy"}),
 el("div",{className:"meta"},el("b",{textContent:s[0].toUpperCase()+s.slice(1)})));c.onclick=()=>job(api("/api/style",{style:s}));g.append(c)});
 const cg=$("#cgrid");cg.innerHTML="";S.customs.forEach(p=>{const c=el("div",{className:"card"+(S.style=="custom:"+p?" on":"")},el("img",{src:"/custom?path="+encodeURIComponent(p),loading:"lazy"}),
 el("div",{className:"meta"},el("small",{textContent:p.split("\\").pop()})));c.onclick=async()=>{await api("/api/usecustom",{path:p});load()};cg.append(c)})}
$("#up").onchange=async e=>{const f=e.target.files[0];if(!f)return;toast("Setting wallpaperâ€¦",[]);await fetch("/api/custom",{method:"POST",headers:{"X-Name":encodeURIComponent(f.name)},body:f});hide();load()};
function renderShelves(){const w=$("#shelves");w.innerHTML="";shelves.groups.forEach((g,gi)=>{
 const head=el("div",{className:"head"},el("input",{value:g.title,oninput:e=>g.title=e.target.value}),
   el("button",{className:"btn ghost",textContent:"ï¼‹ Add",onclick:()=>openDrawer(gi)}),
   el("span",{className:"x",style:"opacity:1",title:"Delete panel",textContent:"âœ•",onclick:()=>{if(confirm(`Delete the "${g.title}" panel? (apps aren't uninstalled)`)){shelves.groups.splice(gi,1);renderShelves()}}}));
 const items=el("div",{className:"items"});
 g.items.forEach((it,ii)=>{const d=el("div",{className:"it",draggable:true},
   el("img",{src:it.icon?`/shelficon?name=${encodeURIComponent(it.icon)}`:`/icon?path=${encodeURIComponent(it.path)}`}),
   el("input",{value:it.label,oninput:e=>it.label=e.target.value}),
   el("span",{className:"x",textContent:"âœ•",title:"Remove",onclick:()=>{g.items.splice(ii,1);renderShelves()}}));
   d.ondragstart=e=>e.dataTransfer.setData("text",JSON.stringify([gi,ii]));items.append(d)});
 const s=el("div",{className:"shelf"},head,items);
 s.ondragover=e=>{e.preventDefault();s.classList.add("drop")};s.ondragleave=()=>s.classList.remove("drop");
 s.ondrop=e=>{e.preventDefault();s.classList.remove("drop");const[a,b]=JSON.parse(e.dataTransfer.getData("text"));const[it]=shelves.groups[a].items.splice(b,1);g.items.push(it);renderShelves()};
 w.append(s)})}
$("#addg").onclick=()=>{shelves.groups.push({title:"New panel",items:[]});renderShelves()};
$("#save").onclick=()=>job(api("/api/shelves",shelves));
async function openDrawer(gi){target=gi;$("#dtarget").textContent=shelves.groups[gi].title;$("#drawer").classList.add("on");if(!apps){$("#alist").textContent="Finding appsâ€¦";apps=await api("/api/apps")}listApps()}
function listApps(){const q=$("#q").value.toLowerCase(),l=$("#alist");l.innerHTML="";apps.filter(a=>a.label.toLowerCase().includes(q)).slice(0,150).forEach(a=>{
 const r=el("div",{className:"app"},el("img",{src:"/icon?path="+encodeURIComponent(a.path),loading:"lazy"}),el("span",{textContent:a.label}));
 r.onclick=()=>{shelves.groups[target].items.push({label:a.label,path:a.path});renderShelves();r.style.opacity=.4};l.append(r)})}
$("#q").oninput=listApps;$("#dclose").onclick=()=>$("#drawer").classList.remove("on");
$("#padd").onclick=()=>{const p=$("#ppath").value.trim().replace(/^"|"$/g,"");if(!p)return;const n=p.split("\\").pop().replace(/\.(exe|lnk|url)$/i,"");
 shelves.groups[target].items.push({label:n,path:p});$("#ppath").value="";renderShelves()};
function toast(t,log){$("#ttitle").innerHTML=`<span class="spin"></span>${t}`;$("#tlog").textContent=log.join("\n");$("#toast").classList.add("on")}
function hide(){$("#toast").classList.remove("on")}
async function job(p){const r=await p;if(r.started===false){toast("Busy, one momentâ€¦",[]);setTimeout(hide,1500);if(W)setTimeout(loadWidgets,1500);return}
 const tick=async()=>{const j=await api("/api/job");toast(j.title,j.log);if(j.busy)return setTimeout(tick,500);
  $("#ttitle").textContent="âœ“ "+j.title.replace("Switching to","Now using");setTimeout(hide,2600);load();loadSetup(false);if($("#widgets").classList.contains("on"))loadWidgets()};tick()}
let W=null;
async function loadWidgets(){W=await api("/api/widgets");
 document.querySelectorAll("#lystyles .opt").forEach(o=>o.classList.toggle("on",o.dataset.style==W.lyrics.style));
 $("#lyhead").checked=W.lyrics.header;
 document.querySelectorAll("[data-w]").forEach(i=>i.checked=!!W.enabled[i.dataset.w]);
 const l=$("#wlist");l.innerHTML="";Object.keys(W.enabled).filter(n=>n!="Lyrics").forEach(n=>{
  const i=el("input",{type:"checkbox",checked:W.enabled[n]});i.dataset.w=n;i.onchange=saveWidgets;
  l.append(el("label",{className:"sw"},i,el("i"),document.createTextNode(n.replace(/([a-z])([A-Z])/g,"$1 $2"))))})}
function saveWidgets(){W.lyrics.header=$("#lyhead").checked;
 document.querySelectorAll("[data-w]").forEach(i=>W.enabled[i.dataset.w]=i.checked);job(api("/api/widgets",W))}
document.querySelectorAll("#lystyles .opt").forEach(o=>o.onclick=()=>{W.lyrics.style=o.dataset.style;
 document.querySelectorAll("#lystyles .opt").forEach(x=>x.classList.toggle("on",x==o));saveWidgets()});
$("#lyhead").onchange=saveWidgets;document.querySelector('[data-w="Lyrics"]').onchange=saveWidgets;
document.querySelector('nav button[data-s="widgets"]').addEventListener("click",loadWidgets);
async function loadSetup(first){const st=await api("/api/setup"),g=$("#steps");g.innerHTML="";
 st.steps.forEach(x=>{const c=el("label",{className:"stepc"},el("input",{type:"checkbox",checked:x.default,value:x.id}),
  el("div",{},el("b",{textContent:x.title}),x.done?el("span",{className:"tag ok",textContent:"DONE"}):"",x.admin?el("span",{className:"tag ad",textContent:"asks Windows"}):"",
  el("small",{textContent:x.desc})));g.append(c)});
 $("#setupnote").textContent=st.installed?"Espresso is installed. Re-run any step to repair it.":"";
 if(first&&!st.installed)document.querySelector('nav button[data-s="setup"]').click()}
$("#install").onclick=()=>{const sel=[...document.querySelectorAll("#steps input:checked")].map(i=>i.value);if(!sel.length)return;
 job(api("/api/setup",{selected:sel,opts:{name:$("#uname").value,hide_icons:$("#hideicons").checked}})).then(()=>setTimeout(()=>loadSetup(false),4000))};
load();loadSetup(true);
</script></body></html>"""

if __name__ == "__main__":
    main()
