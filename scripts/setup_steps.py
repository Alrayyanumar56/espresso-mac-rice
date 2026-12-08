"""Espresso one-click setup (no Claude, no Python needed when run from Espresso.exe).

Every step is idempotent: it checks first and only does what's missing, so re-running is safe.
Steps that need administrator rights show the normal Windows "Yes" prompt to the user.
"""
import glob, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request, zipfile

HOME = os.path.expanduser("~")
LOCAL, APPDATA = os.environ["LOCALAPPDATA"], os.environ["APPDATA"]
NO_WINDOW = 0x08000000
ESP = os.path.join(LOCAL, "Espresso")
DONE = os.path.join(HOME, ".config", "espresso", "installed.json")
MEDIA_ON = os.path.join(HOME, ".config", "espresso", "media.on")

def _theme():
    return sys.modules["theme"]

def sh(cmd, timeout=900):
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                       capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
    return r.returncode, (r.stdout or "") + (r.stderr or "")

def ps_file(path, *args):
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path, *args],
                       capture_output=True, text=True, creationflags=NO_WINDOW)
    if r.returncode:
        raise RuntimeError(((r.stdout or "") + (r.stderr or "")).strip().splitlines()[-1:] or "failed")
    return r.stdout

def scripts(name):
    return os.path.join(_theme().HERE, name)

def exe_cmd(*args):
    """Command line that re-launches this app (exe) or this script (dev) in a given mode."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" ' + " ".join(args)
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{pyw if os.path.exists(pyw) else sys.executable}" "{os.path.join(_theme().HERE, "studio.py")}" ' + " ".join(args)

def run_key(name, value):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)

def installed(winget_id):
    code, out = sh(f"winget list --id {winget_id} -e --accept-source-agreements", 120)
    return winget_id.lower() in out.lower()

def winget(winget_id, scope=None):
    if installed(winget_id):
        print(f"    {winget_id}: already installed"); return
    print(f"    installing {winget_id}…")
    extra = f"--scope {scope}" if scope else ""
    code, out = sh(f"winget install --id {winget_id} -e --silent --accept-package-agreements --accept-source-agreements {extra}", 1200)
    if code and "already installed" not in out.lower():
        raise RuntimeError(f"{winget_id}: " + (out.strip().splitlines() or ["install failed"])[-1])

def wait_for(path, seconds=40):
    for _ in range(seconds * 2):
        if os.path.exists(path): return True
        time.sleep(0.5)
    return False

def start_app(name):
    code, app = sh(f"(Get-StartApps | ? Name -eq '{name}' | Select -First 1).AppID", 60)
    app = app.strip()
    if app:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app}"])
    return bool(app)

def restart_seelen():
    subprocess.run(["taskkill", "/F", "/IM", "seelen-ui.exe"], capture_output=True, creationflags=NO_WINDOW)
    time.sleep(2); start_app("Seelen UI")

# ------------------------------------------------------------------ steps
def step_apps(opts):
    for wid in ("Seelen.SeelenUI", "Flow-Launcher.Flow-Launcher", "QL-Win.QuickLook",
                "JanDeDobbeleer.OhMyPosh", "Fastfetch-cli.Fastfetch"):
        winget(wid, "user")
    omp = shutil.which("oh-my-posh") or os.path.join(LOCAL, r"Microsoft\WindowsApps\oh-my-posh.exe")
    fonts = glob.glob(os.path.join(LOCAL, r"Microsoft\Windows\Fonts\JetBrainsMono*NerdFont*"))
    if not fonts and os.path.exists(omp):
        print("    installing JetBrainsMono Nerd Font…")
        subprocess.run([omp, "font", "install", "JetBrainsMono"], capture_output=True, creationflags=NO_WINDOW)

def step_look(opts):
    th = _theme()
    out = th.render_wallpaper("espresso", "waves")
    ps_file(scripts("apply-colors.ps1"), "-Wallpaper", out, "-BackupDir", os.path.join(HOME, "Documents", "espresso-backup"))
    th.write(th.STATE, "espresso")
    print("    dark mode, latte accent, wallpaper + lock screen")

def step_cursors(opts):
    if os.path.exists(os.path.join(LOCAL, "Cursors", "macOS", "Pointer.cur")):
        print("    already installed"); return
    ps_file(scripts("install-cursors.ps1"))

def step_seelen(opts):
    root = os.path.join(APPDATA, "com.seelen.seelen-ui")
    if not os.path.isdir(root):
        print("    first launch of Seelen UI…"); start_app("Seelen UI")
        if not wait_for(root, 60): raise RuntimeError("Seelen UI didn't start")
        time.sleep(5)
    ps_file(scripts("install-seelen-theme.ps1"))
    print("    top bar + dock themed")

def step_apps_theme(opts):
    th = _theme()
    sys.path.insert(0, th.HERE)
    import importlib
    mc = importlib.import_module("merge_configs")
    flow_settings = os.path.join(APPDATA, r"FlowLauncher\Settings\Settings.json")
    if not os.path.exists(flow_settings):
        exe = os.path.join(LOCAL, "FlowLauncher", "Flow.Launcher.exe")
        if os.path.exists(exe):
            subprocess.Popen([exe]); wait_for(flow_settings, 30); time.sleep(3)
            subprocess.run(["taskkill", "/F", "/IM", "Flow.Launcher.exe"], capture_output=True, creationflags=NO_WINDOW)
    for name in ("terminal", "vscode", "flow", "shell"):
        try:
            getattr(mc, name)()
        except Exception as e:
            print(f"    {name}: skipped ({e})")
    # the PowerShell `theme` command should call this app
    docs = th.documents()
    for sub in ("WindowsPowerShell", "PowerShell"):
        p = os.path.join(docs, sub, "Microsoft.PowerShell_profile.ps1")
        if os.path.exists(p):
            t = open(p, encoding="utf-8-sig").read()
            t = re.sub(r"function theme \{.*?\}\n", "function theme { param([string]$Name = \"list\") & " +
                       exe_cmd("--theme").replace('"', "'") + " $Name }\n", t, flags=re.S) if getattr(sys, "frozen", False) else t
            open(p, "w", encoding="utf-8").write(t)
    exe = os.path.join(LOCAL, "FlowLauncher", "Flow.Launcher.exe")
    if os.path.exists(exe):
        subprocess.Popen([exe])
    print("    Terminal, PowerShell, VS Code, Flow Launcher (Alt+Space)")

def step_explorer(opts):
    dst = os.path.join(LOCAL, "ExplorerBlurMica")
    code, out = sh("reg query HKLM\\SOFTWARE\\Classes\\CLSID /s /f ExplorerBlurMica /d", 120)
    if "ExplorerBlurMica" in out:
        print("    already registered"); shutil.copy2(os.path.join(_theme().A, "explorer", "config.ini"), dst); return
    print("    downloading ExplorerBlurMica…")
    rel = json.load(urllib.request.urlopen("https://api.github.com/repos/Maplespe/ExplorerBlurMica/releases/latest", timeout=30))
    url = next(a["browser_download_url"] for a in rel["assets"] if a["name"].endswith("x64.zip"))
    tmp = tempfile.mkdtemp(); z = os.path.join(tmp, "r.zip"); urllib.request.urlretrieve(url, z)
    zipfile.ZipFile(z).extractall(tmp)
    rel_dir = os.path.dirname(next(iter(glob.glob(os.path.join(tmp, "**", "ExplorerBlurMica.dll"), recursive=True))))
    shutil.copytree(rel_dir, dst, dirs_exist_ok=True)
    shutil.copy2(os.path.join(_theme().A, "explorer", "config.ini"), dst)
    print("    click Yes on the Windows prompt to enable Explorer glass")
    sh(f"Start-Process regsvr32.exe -ArgumentList '/s \"{dst}\\ExplorerBlurMica.dll\"' -Verb RunAs -Wait", 600)
    print("    open a new Explorer window to see it")

def auto_shelves():
    """Sort desktop shortcuts into Games / Apps / Dev & Tools with simple rules."""
    th = _theme()
    out = ps_file(scripts("extract-icons.ps1"))
    sh_ = "$s=New-Object -ComObject WScript.Shell; "
    games = re.compile(r"\\games?\\|steamapps|steam://|epic ?games|com\.epicgames|riot|ubisoft|\\ea |battle\.net|gog|xbox|minecraft|launcher\.exe", re.I)
    dev = re.compile(r"visual studio|vs ?code|\bcode\b|git|docker|terminal|powershell|python|node|scrcpy|postman|jetbrains|android studio|"
                     r"icue|corsair|ryzen|armoury|msi |logitech|razer|steelseries|nvidia|amd |mouse|keyboard|audio|flow launcher|quicklook|windhawk|powertoys|everything", re.I)
    launchers = re.compile(r"^(steam|epic games launcher|battle\.net|ubisoft connect|ea app|gog galaxy|riot client)$", re.I)
    groups = {"Games": [], "Apps": [], "Dev & Tools": []}
    for line in out.splitlines():
        if line.count("|") != 2: continue
        name, path, icon = line.split("|")
        target = ""
        if path.lower().endswith(".lnk"):
            _, target = sh(sh_ + f"$s.CreateShortcut('{path}').TargetPath", 30)
        elif path.lower().endswith(".url"):
            target = open(path, encoding="utf-8", errors="ignore").read()
        blob = f"{name} {target}"
        label = re.sub(r"\.exe$", "", name, flags=re.I).replace(" - Shortcut", "").strip()
        grp = "Games" if (games.search(blob) or launchers.match(label)) else "Dev & Tools" if dev.search(blob) else "Apps"
        groups[grp].append({"label": label[:18], "path": path, "icon": icon})
    # tidy the icons like the hand-made version (trim + square)
    from PIL import Image
    for g in groups.values():
        for it in g:
            p = os.path.join(th.documents(), "Rainmeter", "Skins", "Espresso", "@Resources", "icons", it["icon"])
            try:
                im = Image.open(p).convert("RGBA"); bb = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
                if bb: im = im.crop(bb)
                w, h = im.size; s = max(w, h); c = Image.new("RGBA", (s, s), (0, 0, 0, 0)); c.alpha_composite(im, ((s - w) // 2, (s - h) // 2))
                c.resize((192, 192), Image.LANCZOS).save(p)
            except Exception:
                pass
    sides = {"Games": "left", "Apps": "left", "Dev & Tools": "right"}
    import ctypes
    cfg = {"name": "",
           "screen_width": ctypes.windll.user32.GetSystemMetrics(0), "system_side": "right",
           "groups": [{"title": k, "side": sides[k], "items": v} for k, v in groups.items() if v]}
    return cfg

def step_widgets(opts):
    th = _theme()
    rm = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Rainmeter", "Rainmeter.exe")
    if not os.path.exists(rm):
        print("    installing Rainmeter (click Yes on the Windows prompt)…")
        winget("Rainmeter.Rainmeter", "machine")
    cfg_path = os.path.join(HOME, ".config", "espresso", "shelves.json")
    if os.path.exists(cfg_path):
        print("    keeping your existing panels")
    else:
        cfg = auto_shelves(); cfg["name"] = opts.get("name", "").strip()
        os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
        json.dump(cfg, open(cfg_path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
        print("    sorted your desktop: " + ", ".join(f"{g['title']} ({len(g['items'])})" for g in cfg["groups"]))
    import contextlib, io
    gen = os.path.join(th.HERE, "gen_rainmeter.py")
    ini = os.path.join(APPDATA, "Rainmeter", "Rainmeter.ini")
    args = [gen, cfg_path] + ([] if os.path.exists(ini) and "Espresso" in open(ini, encoding="utf-16", errors="ignore").read() else ["--force-ini"])
    if os.path.exists(rm):
        subprocess.run(["taskkill", "/F", "/IM", "Rainmeter.exe"], capture_output=True, creationflags=NO_WINDOW)
    with contextlib.redirect_stdout(io.StringIO()):
        th.run_inprocess(th.read(gen), args)
    key = th.read(th.STATE).strip() if os.path.exists(th.STATE) else "espresso"
    if key != "espresso":
        th.do_rainmeter(th.Tint(th.THEMES[key]), key, False)
    if os.path.exists(rm):
        subprocess.Popen([rm]); time.sleep(3)
    if opts.get("hide_icons"):
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "HideIcons", 0, winreg.REG_DWORD, 1)
        subprocess.run(["taskkill", "/F", "/IM", "explorer.exe"], capture_output=True, creationflags=NO_WINDOW)
        time.sleep(2); subprocess.Popen(["explorer.exe"]); time.sleep(4)
        restart_seelen()   # an Explorer restart drops the top bar's reserved space
        print("    desktop icons hidden (right-click desktop > View > Show desktop icons to undo)")

def step_rgb(opts):
    """Keyboard & mouse lighting for any brand. Never writes to device memory (a Redragon write once
    scrambled a mouse's buttons): only live-control APIs are used."""
    th = _theme()
    os.makedirs(ESP, exist_ok=True)
    th.enable_dynamic_lighting()
    lamps = th.lamp_devices()
    if lamps:
        print("    Dynamic Lighting: " + ", ".join(lamps) + " follow the theme colour")
    code, out = sh("Get-Process iCUE -ErrorAction SilentlyContinue | Select -First 1 -Expand Id", 30)
    if out.strip():
        shutil.copy2(os.path.join(th.A, "rgb", "espresso_rgb.py"), ESP)
        run_key("EspressoRGB", exe_cmd("--rgb"))
        sh("Get-CimInstance Win32_Process | ? { $_.CommandLine -match 'espresso_rgb|--rgb' -and $_.ProcessId -ne $PID } | % { Stop-Process -Id $_.ProcessId -Force }", 60)
        th.spawn(exe_cmd("--rgb"))
        print("    Corsair (iCUE): theme gradient on")
    elif not lamps:
        print("    no compatible lights found. Devices that support Windows Dynamic Lighting will follow the theme")
        print("    automatically; others: set the colour in your keyboard/mouse brand's own app")

def step_topbar(opts):
    th = _theme()
    os.makedirs(ESP, exist_ok=True)
    shutil.copy2(os.path.join(th.A, "topbar", "topbar_toggle.py"), ESP)
    shutil.copy2(os.path.join(th.A, "seelen", "theme", "topbar-clear.css"), ESP)
    run_key("EspressoTopbar", exe_cmd("--topbar"))
    sh("Get-CimInstance Win32_Process | ? { $_.CommandLine -match 'topbar_toggle|--topbar' -and $_.ProcessId -ne $PID } | % { Stop-Process -Id $_.ProcessId -Force }", 60)
    _theme().spawn(exe_cmd("--topbar"))
    print("    double-click the top bar to toggle clear glass")

def step_media(opts):
    th = _theme()
    os.makedirs(os.path.dirname(MEDIA_ON), exist_ok=True)
    open(MEDIA_ON, "w").write("1")
    cfg = os.path.join(HOME, ".config", "espresso", "shelves.json")
    if os.path.exists(cfg):          # (re)build the widgets so the Lyrics one exists, in the current theme colours
        key = th.read(th.STATE).strip() if os.path.exists(th.STATE) else "espresso"
        th.do_rainmeter(th.Tint(th.THEMES[key]), key, True)
    run_key("EspressoMedia", exe_cmd("--media"))
    sh("Get-CimInstance Win32_Process | ? { $_.CommandLine -match '--media' -and $_.ProcessId -ne $PID } | % { Stop-Process -Id $_.ProcessId -Force }", 60)
    th.spawn(exe_cmd("--media"))
    print("    hover or tap the music chip in the dock; lyrics appear on the desktop while a song plays")

def step_shortcuts(opts):
    th = _theme()
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        th.install_shortcuts()
    if getattr(sys, "frozen", False):
        lnk = os.path.join(APPDATA, r"Microsoft\Windows\Start Menu\Programs\Espresso.lnk")
        sh(f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}'); $s.TargetPath='{sys.executable}'; $s.Save()", 60)
    print("    Start menu: Espresso + 'Theme - …' entries (Alt+Space finds them)")

def step_optimize(opts):
    import winreg
    cdm = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, cdm) as k:
        for v in ("SubscribedContent-338388Enabled", "SubscribedContent-338389Enabled", "SubscribedContent-338393Enabled",
                  "SubscribedContent-353694Enabled", "SubscribedContent-353696Enabled", "SystemPaneSuggestionsEnabled",
                  "SoftLandingEnabled", "SilentInstalledAppsEnabled"):
            winreg.SetValueEx(k, v, 0, winreg.REG_DWORD, 0)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo") as k:
        winreg.SetValueEx(k, "Enabled", 0, winreg.REG_DWORD, 0)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"System\GameConfigStore") as k:
        winreg.SetValueEx(k, "GameDVR_Enabled", 0, winreg.REG_DWORD, 0)
    print("    Windows ads/tips off, advertising ID off, background game recording off")

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"

def autostart_entries():
    """Run-key name -> command for every Espresso piece that is installed and needs starting at login.
    Seelen UI isn't listed: it starts itself through its own scheduled task."""
    e = {}
    rm = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Rainmeter", "Rainmeter.exe")
    if os.path.exists(rm): e["Rainmeter"] = f'"{rm}"'
    flow = os.path.join(LOCAL, "FlowLauncher", "Flow.Launcher.exe")
    if os.path.exists(flow): e["Flow.Launcher"] = f'"{flow}"'
    ql = os.path.join(LOCAL, "Programs", "QuickLook", "QuickLook.exe")
    if os.path.exists(ql): e["QuickLook"] = f'"{ql}" /autorun'
    if os.path.exists(MEDIA_ON):   # the media helper also runs the top bar helper (one process, not two)
        e["EspressoMedia"] = exe_cmd("--media")
    elif os.path.exists(os.path.join(ESP, "topbar_toggle.py")):
        e["EspressoTopbar"] = exe_cmd("--topbar")
    if os.path.exists(os.path.join(ESP, "espresso_rgb.py")):   # its own process: an iCUE crash can't take the music down
        e["EspressoRGB"] = exe_cmd("--rgb")
    return e

TASK = "Espresso Startup"
TASK_STATE = os.path.join(HOME, ".config", "espresso", "startup-task")

def _split(cmd):
    m = re.match(r'\s*"([^"]+)"\s*(.*)$', cmd) or re.match(r"\s*(\S+)\s*(.*)$", cmd)
    return m[1], m[2]

def register_task(entries):
    """One logon task that starts every piece at once. Windows starts Run-key apps late and one after
    another (behind Steam, Docker and the rest), which kept the widgets away for ~2 minutes; a logon
    task starts the moment you sign in. Per-user, so no admin prompt. Priority 4 = normal, not the
    below-normal default that the started apps would inherit.
    A single action, `--startup`, launches everything detached and exits: a task's actions run one after
    another and each waits for the last to exit, so listing Rainmeter etc. directly blocked the rest."""
    q = lambda v: "'" + v.replace("'", "''") + "'"
    exe, arg = _split(exe_cmd("--startup"))
    acts = f"(New-ScheduledTaskAction -Execute {q(exe)} -Argument {q(arg)})"
    code, out = sh(f"""$u="$env:USERDOMAIN\\$env:USERNAME"
$s=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0 -Priority 4 -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName {q(TASK)} -Action @({acts}) -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $u) `
  -Principal (New-ScheduledTaskPrincipal -UserId $u -LogonType Interactive -RunLevel Limited) -Settings $s `
  -Description 'Starts the Espresso widgets, launcher and helpers as soon as you sign in.' -Force -ErrorAction Stop | Out-Null
'ok'""", 60)
    return code == 0 and "ok" in out

def launch_all():
    """`Espresso.exe --startup` (the logon task): start every installed piece now, detached, and return."""
    import shlex
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_MEI", "_PYI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:   # already running (startup ran twice, or you started it): skip, QuickLook would complain in a dialog
        running = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, creationflags=NO_WINDOW, timeout=20).stdout.lower()
    except Exception:
        running = ""
    for name, cmd in autostart_entries().items():
        exe, arg = _split(cmd)
        base = os.path.basename(exe).lower()
        if base != "espresso.exe" and f'"{base}"' in running:     # Espresso's own helpers check for themselves
            continue
        argv = [exe] + [a.strip('"') for a in shlex.split(arg, posix=False)]
        for flags in (0x01000000, 0):        # break away from the task's job when allowed, so ending it can't take them down
            try:
                subprocess.Popen(argv, env=env, close_fds=True, creationflags=NO_WINDOW | 0x00000200 | flags)
                break
            except OSError:
                continue

def task_exists():
    return subprocess.run(["schtasks", "/Query", "/TN", TASK], capture_output=True, creationflags=NO_WINDOW).returncode == 0

def ensure_autostart(force=False):
    """Start every installed piece at sign-in: through the logon task when possible (fast), else the
    HKCU Run key (no admin either way). With force, also re-enable Run entries switched off in
    Task Manager > Startup apps. Returns the names it changed."""
    import winreg
    entries, changed = autostart_entries(), []
    if not entries:
        return changed
    want = json.dumps({"task": 2, **entries}, sort_keys=True)   # bump "task" when the task's shape changes
    have = open(TASK_STATE, encoding="utf-8").read() if os.path.exists(TASK_STATE) else ""
    ok = have == want and not force and task_exists()
    if not ok:
        ok = register_task(entries)
        if ok:
            os.makedirs(os.path.dirname(TASK_STATE), exist_ok=True)
            open(TASK_STATE, "w", encoding="utf-8").write(want)
            if have != want: changed = list(entries)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as run, winreg.CreateKey(winreg.HKEY_CURRENT_USER, APPROVED) as appr:
        for name, cmd in entries.items():
            try:
                winreg.QueryValueEx(run, name); present = True
            except FileNotFoundError:
                present = False
            if ok:                       # the task starts it; a Run entry would start it a second time, late
                if present:
                    winreg.DeleteValue(run, name)
                continue
            if not present:
                winreg.SetValueEx(run, name, 0, winreg.REG_SZ, cmd); changed.append(name)
            if force:
                try:
                    flag = winreg.QueryValueEx(appr, name)[0]
                    if flag and flag[0] & 1:          # odd first byte = disabled in Task Manager
                        winreg.SetValueEx(appr, name, 0, winreg.REG_BINARY, b"\x02" + b"\x00" * 11)
                        if name not in changed: changed.append(name)
                except FileNotFoundError:
                    pass
    return changed

def step_autostart(opts):
    names = autostart_entries()
    if not names:
        print("    nothing installed yet to start"); return
    ensure_autostart(force=True)
    rm = names.get("Rainmeter")
    code, out = sh("Get-Process Rainmeter -ErrorAction SilentlyContinue | Select -First 1 -Expand Id", 30)
    if rm and not out.strip():
        subprocess.Popen(rm.strip('"'))
    print("    starts with Windows: " + ", ".join(n.replace("Espresso", "Espresso ").replace("Flow.Launcher", "Flow Launcher")
                                                 for n in names) + " (Seelen UI starts itself)")

STEPS = [
    ("apps",     "Install the apps",            "Seelen UI (top bar + dock), Flow Launcher, QuickLook, prompt tools, font", True,  False, step_apps),
    ("look",     "Colours & wallpaper",         "Dark mode, latte accent, coffee wallpaper and lock screen",               True,  False, step_look),
    ("cursors",  "macOS cursors",               "Mac-style mouse pointers",                                                 True,  False, step_cursors),
    ("seelen",   "Top bar & dock",              "Glass top bar and magnifying, bouncing dock",                              True,  False, step_seelen),
    ("appsthm",  "Theme your apps",             "Windows Terminal, PowerShell prompt, VS Code, Flow Launcher",              True,  False, step_apps_theme),
    ("explorer", "Frosted Explorer",            "Real blurred glass in File Explorer",                                      True,  True,  step_explorer),
    ("widgets",  "Desktop widgets & panels",    "Clock, system stats and glass panels with all your apps",                  True,  True,  step_widgets),
    ("rgb",      "Keyboard & mouse lighting",   "RGB keyboards and mice follow the theme (any brand with Windows Dynamic Lighting, plus Corsair iCUE)", True,  False, step_rgb),
    ("topbar",   "Double-click clear top bar",  "Double-click the top bar to make it clear",                               True,  False, step_topbar),
    ("media",    "Now Playing & lyrics",        "Hover or tap the dock's music chip to seek, skip and pause; synced lyrics on the desktop", True, False, step_media),
    ("shortcut", "Shortcuts",                   "Espresso and theme entries in the Start menu",                             True,  False, step_shortcuts),
    ("autostart","Start with Windows",          "Widgets, launcher and helpers come back by themselves after a restart",   True,  False, step_autostart),
    ("optimize", "Light clean-up",             "Turn off Windows ads, tips and background game recording",                 False, False, step_optimize),
]

def run(selected, opts):
    done = json.load(open(DONE)) if os.path.exists(DONE) else {}
    for sid, title, _, _, admin, fn in STEPS:
        if sid not in selected:
            continue
        print(f"▸ {title}" + ("  (Windows will ask for permission)" if admin else ""))
        try:
            fn(opts); done[sid] = time.strftime("%Y-%m-%d %H:%M"); print("  ✓ done")
        except Exception as e:
            print(f"  ✗ {e}")
    os.makedirs(os.path.dirname(DONE), exist_ok=True)
    json.dump(done, open(DONE, "w"), indent=2)
    print("All finished. Enjoy ☕")
