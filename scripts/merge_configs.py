"""Merge the Espresso look into existing app configs without wiping user settings.

Usage: python merge_configs.py <terminal|vscode|flow|shell|all>
Every file is backed up next to itself as <file>.espresso-bak before writing.
"""
import json, os, re, shutil, sys, glob

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")
HOME = os.path.expanduser("~")

def load_jsonc(path):
    txt = open(path, encoding="utf-8-sig").read()
    txt = re.sub(r'(?m)^\s*//.*$', '', txt)            # line comments
    txt = re.sub(r',(\s*[}\]])', r'\1', txt)            # trailing commas
    return json.loads(txt)

def backup(path):
    if os.path.exists(path):
        shutil.copy2(path, path + ".espresso-bak")

def terminal():
    cands = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Packages\Microsoft.WindowsTerminal_*\LocalState\settings.json"))
    if not cands:
        print("Windows Terminal settings not found (open Terminal once)"); return
    p = cands[0]; s = load_jsonc(p); a = json.load(open(os.path.join(ASSETS, "terminal", "windows-terminal.json")))
    backup(p)
    names = {x["name"] for x in a["schemes"]}
    s["schemes"] = [x for x in s.get("schemes", []) if x.get("name") not in names] + a["schemes"]
    tnames = {x["name"] for x in a["themes"]}
    s["themes"] = [x for x in s.get("themes", []) if x.get("name") not in tnames] + a["themes"]
    s["theme"] = a["theme"]
    s.setdefault("profiles", {}).setdefault("defaults", {}).update(a["profiles.defaults"])
    s.update(a["top-level"])
    json.dump(s, open(p, "w", encoding="utf-8"), indent=4); print("terminal:", p)

def vscode():
    p = os.path.expandvars(r"%APPDATA%\Code\User\settings.json")
    if not os.path.exists(p):
        print("VS Code settings not found"); return
    s = load_jsonc(p); a = json.load(open(os.path.join(ASSETS, "vscode", "settings.json")))
    backup(p); s.update(a)
    json.dump(s, open(p, "w", encoding="utf-8"), indent=4); print("vscode:", p)

def flow():
    tdir = os.path.expandvars(r"%APPDATA%\FlowLauncher\Themes")
    sp = os.path.expandvars(r"%APPDATA%\FlowLauncher\Settings\Settings.json")
    if not os.path.exists(sp):
        print("Flow Launcher settings not found: start Flow Launcher once, quit it, rerun"); return
    os.makedirs(tdir, exist_ok=True)
    shutil.copy2(os.path.join(ASSETS, "flow", "Espresso.xaml"), tdir)
    s = json.load(open(sp, encoding="utf-8-sig")); backup(sp)
    s.update({"Theme": "Espresso", "Hotkey": "Alt + Space", "UseDropShadowEffect": True,
              "QueryBoxFont": "Segoe UI Variable Display", "ResultFont": "Segoe UI Variable Text", "HideNotifyIcon": True})
    json.dump(s, open(sp, "w", encoding="utf-8"), indent=2); print("flow:", sp, "(restart Flow Launcher)")

PROFILE_BLOCK = r'''
# >>> espresso-mac-rice >>>
$env:POSH_DISABLE_UPDATE_CHECK=1
oh-my-posh init powershell --config "$HOME\.config\coffee\espresso.omp.json" | Invoke-Expression
Set-PSReadLineOption -Colors @{ Command="#C8A27A"; Parameter="#8FA6B8"; String="#A3B07A"; Operator="#E0B872"; Variable="#EADBC8"; Comment="#6B5446"; InlinePrediction="#6B5446" } -ErrorAction SilentlyContinue
if ($Host.Name -eq "ConsoleHost" -and -not $env:TERM_PROGRAM) { fastfetch }
function theme { param([string]$Name = "list") python "$HOME\.claude\skills\espresso-mac-rice\scripts\theme.py" $Name }
# <<< espresso-mac-rice <<<
'''

def shell():
    cdir = os.path.join(HOME, ".config", "coffee"); fdir = os.path.join(HOME, ".config", "fastfetch")
    os.makedirs(cdir, exist_ok=True); os.makedirs(fdir, exist_ok=True)
    shutil.copy2(os.path.join(ASSETS, "terminal", "espresso.omp.json"), cdir)
    shutil.copy2(os.path.join(ASSETS, "terminal", "cup.txt"), fdir)
    cfg = open(os.path.join(ASSETS, "terminal", "fastfetch.jsonc"), encoding="utf-8").read()
    cfg = cfg.replace("~/.config/fastfetch/cup.txt", os.path.join(fdir, "cup.txt").replace("\\", "/"))
    open(os.path.join(fdir, "config.jsonc"), "w", encoding="utf-8").write(cfg)
    import subprocess  # ask Windows: Documents may be redirected (e.g. to OneDrive)
    docs = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('MyDocuments')"],
                          capture_output=True, text=True).stdout.strip() or os.path.join(HOME, "Documents")
    for sub in ("WindowsPowerShell", "PowerShell"):
        p = os.path.join(docs, sub, "Microsoft.PowerShell_profile.ps1")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        cur = open(p, encoding="utf-8-sig").read() if os.path.exists(p) else ""
        if ">>> espresso-mac-rice >>>" not in cur:
            backup(p); open(p, "a", encoding="utf-8").write(PROFILE_BLOCK); print("profile:", p)

if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    for name, fn in (("terminal", terminal), ("vscode", vscode), ("flow", flow), ("shell", shell)):
        if what in (name, "all"):
            fn()
