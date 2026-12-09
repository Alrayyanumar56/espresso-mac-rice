"""Espresso's system controls for the Shell sidebar and side panel: volume, screen brightness, night light,
Bluetooth, the network, workspaces (Windows' virtual desktops) and the hidden tray icons.

Everything talks to Windows directly (Core Audio through raw COM, DDC/CI for monitor brightness, the WinRT radio
API, the registry), so nothing extra runs in the background. Every function is safe to call from any thread and
returns quickly; slow things (monitor brightness over DDC/CI) are cached and done on a worker thread.
"""
import ctypes, ctypes.wintypes as W, os, subprocess, threading, time, uuid, winreg

user32 = ctypes.WinDLL("user32")
ole32 = ctypes.windll.ole32
NO_WINDOW = 0x08000000


class _GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]
    def __init__(self, s):
        u = uuid.UUID(s); super().__init__(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))


def _vt(p, i, *args):
    """Call COM method i on interface pointer p."""
    vt = ctypes.cast(ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    types = [ctypes.c_void_p if type(a) is _BYREF else type(a) for a in args]
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(vt[i])(p, *args)

_BYREF = type(ctypes.byref(ctypes.c_int()))


def _release(p):
    if p:
        vt = ctypes.cast(ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vt[2])(p)


# ----------------------------------------------------------------- volume (the default speakers)
_vol_lock = threading.Lock()

def _endpoint():
    ole32.CoInitializeEx(None, 0)
    enum = ctypes.c_void_p()
    if ole32.CoCreateInstance(ctypes.byref(_GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 1,
                              ctypes.byref(_GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(enum)):
        return None
    dev, vol = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        if _vt(enum, 4, ctypes.c_int(0), ctypes.c_int(1), ctypes.byref(dev)):          # GetDefaultAudioEndpoint
            return None
        iid = _GUID("5CDF2C82-841E-4546-9722-0CF74078229A")                         # IAudioEndpointVolume
        if _vt(dev, 3, ctypes.byref(iid), ctypes.c_uint(23), ctypes.c_void_p(), ctypes.byref(vol)):   # Activate
            return None
        return vol
    finally:
        _release(dev); _release(enum)


def volume():
    """{'level': 0-100, 'muted': bool} for the default speakers (level -1 when there are none)."""
    with _vol_lock:
        v = _endpoint()
        if not v:
            return {"level": -1, "muted": False}
        try:
            f, m = ctypes.c_float(), W.BOOL()
            _vt(v, 9, ctypes.byref(f))                    # GetMasterVolumeLevelScalar
            _vt(v, 15, ctypes.byref(m))                   # GetMute
            return {"level": round(f.value * 100), "muted": bool(m.value)}
        finally:
            _release(v)


def set_volume(level=None, muted=None):
    with _vol_lock:
        v = _endpoint()
        if not v:
            return
        try:
            if level is not None:
                _vt(v, 7, ctypes.c_float(max(0, min(100, float(level))) / 100), ctypes.c_void_p())   # SetMasterVolumeLevelScalar
                if muted is None and float(level) > 0:
                    _vt(v, 14, W.BOOL(False), ctypes.c_void_p())                                   # moving it unmutes
            if muted is not None:
                _vt(v, 14, W.BOOL(bool(muted)), ctypes.c_void_p())                                 # SetMute
        finally:
            _release(v)


# ----------------------------------------------------------------- brightness (DDC/CI: external monitors)
class _PM(ctypes.Structure):
    _fields_ = [("h", W.HANDLE), ("desc", W.WCHAR * 128)]

_bright = {"value": None, "at": 0.0, "busy": False, "want": None}

def _physical():
    dx = ctypes.windll.dxva2
    out = []
    MONENUMPROC = ctypes.WINFUNCTYPE(W.BOOL, W.HANDLE, W.HDC, ctypes.POINTER(W.RECT), W.LPARAM)
    def cb(hm, *_):
        n = W.DWORD()
        if dx.GetNumberOfPhysicalMonitorsFromHMONITOR(hm, ctypes.byref(n)) and n.value:
            arr = (_PM * n.value)()
            if dx.GetPhysicalMonitorsFromHMONITOR(hm, n.value, arr):
                out.extend(arr)
        return True
    user32.EnumDisplayMonitors(None, None, MONENUMPROC(cb), 0)
    return out

def _bright_worker():
    dx = ctypes.windll.dxva2
    try:
        mons = _physical()
        try:
            want = _bright["want"]
            if want is not None:
                _bright["want"] = None
                for m in mons:
                    lo, cur, hi = W.DWORD(), W.DWORD(), W.DWORD()
                    if dx.GetMonitorBrightness(m.h, ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)):
                        dx.SetMonitorBrightness(m.h, round(lo.value + (hi.value - lo.value) * want / 100))
                _bright["value"] = want
            else:
                vals = []
                for m in mons:
                    lo, cur, hi = W.DWORD(), W.DWORD(), W.DWORD()
                    if dx.GetMonitorBrightness(m.h, ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)) and hi.value > lo.value:
                        vals.append(round((cur.value - lo.value) * 100 / (hi.value - lo.value)))
                _bright["value"] = vals[0] if vals else -1      # -1: no screen here takes brightness commands
        finally:
            for m in mons:
                dx.DestroyPhysicalMonitor(m.h)
    except Exception:
        _bright["value"] = -1
    _bright["at"], _bright["busy"] = time.time(), False
    if _bright["want"] is not None:                              # moved again while we were busy
        _bright["busy"] = True
        threading.Thread(target=_bright_worker, daemon=True).start()

def brightness():
    """0-100, -1 when no screen supports it, None while it's still being read."""
    if not _bright["busy"] and time.time() - _bright["at"] > 30:
        _bright["busy"] = True
        threading.Thread(target=_bright_worker, daemon=True).start()
    return _bright["value"]

def set_brightness(v):
    _bright["want"] = max(0, min(100, int(v)))
    _bright["value"] = _bright["want"]
    if not _bright["busy"]:
        _bright["busy"] = True
        threading.Thread(target=_bright_worker, daemon=True).start()


# ----------------------------------------------------------------- night light (Windows' warm screen at night)
_NL = (r"Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\DefaultAccount\Current"
       r"\default$windows.data.bluelightreduction.bluelightreductionstate"
       r"\windows.data.bluelightreduction.bluelightreductionstate")

def night_light():
    """True / False, or None when Windows hasn't set night light up yet."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _NL) as k:
            d = winreg.QueryValueEx(k, "Data")[0]
        return d[18] == 0x15
    except Exception:
        return None

def set_night_light(on):
    """Flip Windows' own night light switch (the same stored state the Settings app and quick settings use)."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _NL, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            d = bytearray(winreg.QueryValueEx(k, "Data")[0])
            if on and d[18] == 0x13:
                d = d[:18] + bytearray([0x15]) + d[19:23] + bytearray([0x10, 0x00]) + d[23:]
            elif not on and d[18] == 0x15:
                d = d[:18] + bytearray([0x13]) + d[19:23] + d[25:]
            else:
                return
            for i in range(10, 15):                            # newer timestamp, or Windows ignores the change
                if d[i] != 0xFF:
                    d[i] += 1
                    break
            winreg.SetValueEx(k, "Data", 0, winreg.REG_BINARY, bytes(d))
    except Exception:
        pass


# ----------------------------------------------------------------- Bluetooth (WinRT radios)
_bt = {"state": None, "at": 0.0}

def _radios():
    import asyncio
    from winrt.windows.devices.radios import Radio
    async def go():
        await Radio.request_access_async()
        return list(await Radio.get_radios_async())
    return asyncio.run(go())

def bluetooth():
    """True / False, or None when there's no Bluetooth (cached for 5 s)."""
    if time.time() - _bt["at"] > 5:
        _bt["at"] = time.time()
        try:
            r = next((r for r in _radios() if int(r.kind) == 3), None)       # RadioKind.BLUETOOTH
            _bt["state"] = None if r is None else int(r.state) == 1          # RadioState.ON
        except Exception:
            _bt["state"] = None
    return _bt["state"]

def set_bluetooth(on):
    import asyncio
    try:
        r = next((r for r in _radios() if int(r.kind) == 3), None)
        if r:
            asyncio.run(_set_radio(r, on))
            _bt["state"], _bt["at"] = bool(on), time.time()
    except Exception:
        pass

async def _set_radio(r, on):
    await r.set_state_async(1 if on else 2)


# ----------------------------------------------------------------- network (connected? wired or Wi-Fi?)
_net = {"v": None, "at": 0.0}

def network():
    """{'kind': 'wifi' | 'wired' | 'none', 'name': ...}: what the PC is connected through (checked every 15 s)."""
    if _net["v"] is None or time.time() - _net["at"] > 15:
        _net["v"], _net["at"] = _network(), time.time()
    return _net["v"]

def _network():
    try:
        out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, timeout=3,
                             creationflags=NO_WINDOW).stdout
        ssid = next((l.split(":", 1)[1].strip() for l in out.splitlines() if l.strip().startswith("SSID") and "BSSID" not in l), "")
        state = next((l.split(":", 1)[1].strip().lower() for l in out.splitlines() if l.strip().startswith("State")), "")
        if ssid and state == "connected":
            return {"kind": "wifi", "name": ssid}
    except Exception:
        pass
    try:
        flags = W.DWORD()
        if ctypes.windll.wininet.InternetGetConnectedState(ctypes.byref(flags), 0):
            return {"kind": "wired", "name": "Ethernet"}
    except Exception:
        pass
    return {"kind": "none", "name": "Offline"}


# ----------------------------------------------------------------- workspaces (virtual desktops)
# Windows' own virtual desktops, through the interface Task View itself uses (the keyboard shortcuts can be blocked
# and the registry copy of the list is only written at sign-out, so neither is reliable).
_VDM = {}
_P = ctypes.POINTER(ctypes.c_void_p)
_vd_pool = None

def _on_vd_thread(fn):
    """Run on the one thread that owns the desktop manager (COM objects are per thread; the page's calls each come
    on a new thread)."""
    global _vd_pool
    if _vd_pool is None:
        from concurrent.futures import ThreadPoolExecutor
        _vd_pool = ThreadPoolExecutor(1, "espresso-desktops")
    def wrapped(*a, **k):
        return _vd_pool.submit(fn, *a, **k).result(5)
    wrapped.__name__ = fn.__name__
    return wrapped

def _fn(p, i, *types):
    vt = ctypes.cast(ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(vt[i])

def _vdm():
    """IVirtualDesktopManagerInternal (Windows 11 24H2 and later), one per thread."""
    tid = threading.get_ident()
    if _VDM.get(tid):
        return _VDM[tid]
    ole32.CoInitializeEx(None, 0)
    sp, m = ctypes.c_void_p(), ctypes.c_void_p()
    if ole32.CoCreateInstance(ctypes.byref(_GUID("C2F03A33-21F5-47FA-B4BB-156362A2F239")), None, 4,
                              ctypes.byref(_GUID("6D5140C1-7436-11CE-8034-00AA006009FA")), ctypes.byref(sp)):
        return None
    hr = _fn(sp, 3, ctypes.POINTER(_GUID), ctypes.POINTER(_GUID), _P)(
        sp, ctypes.byref(_GUID("C5E0CDCA-7B6E-41B2-9FC4-D93975CC467B")), ctypes.byref(_GUID("53F5CA0B-158F-4124-900C-057158060B27")),
        ctypes.byref(m))
    _release(sp)
    if hr:
        return None
    _VDM[tid] = m
    return m

def _desktops(m):
    arr = ctypes.c_void_p()
    if _fn(m, 7, _P)(m, ctypes.byref(arr)):
        return []
    n = ctypes.c_uint(); _fn(arr, 3, ctypes.POINTER(ctypes.c_uint))(arr, ctypes.byref(n))
    out = []
    for i in range(n.value):
        d = ctypes.c_void_p()
        if not _fn(arr, 4, ctypes.c_uint, ctypes.POINTER(_GUID), _P)(arr, i, ctypes.byref(_GUID("3F07F4BE-B107-441A-AF0F-39D82529072C")), ctypes.byref(d)):
            out.append(d)
    _release(arr)
    return out

def _gid(d):
    g = _GUID("00000000-0000-0000-0000-000000000000"); _fn(d, 4, ctypes.POINTER(_GUID))(d, ctypes.byref(g))
    return bytes(memoryview(g))

@_on_vd_thread
def workspaces():
    """{'count': n, 'current': index}."""
    try:
        m = _vdm()
        if m:
            ds = _desktops(m)
            cur = ctypes.c_void_p(); _fn(m, 6, _P)(m, ctypes.byref(cur))
            c = _gid(cur); _release(cur)
            ids = [_gid(d) for d in ds]
            for d in ds:
                _release(d)
            return {"count": max(1, len(ids)), "current": ids.index(c) if c in ids else 0}
    except Exception:
        pass
    return {"count": 1, "current": 0}

@_on_vd_thread
def go_workspace(i):
    try:
        m = _vdm()
        ds = _desktops(m)
        if 0 <= int(i) < len(ds):
            _fn(m, 9, ctypes.c_void_p)(m, ds[int(i)])                       # SwitchDesktop
        for d in ds:
            _release(d)
    except Exception:
        pass

@_on_vd_thread
def new_workspace():
    try:
        m = _vdm()
        d = ctypes.c_void_p()
        if not _fn(m, 11, _P)(m, ctypes.byref(d)):                         # CreateDesktop
            _fn(m, 9, ctypes.c_void_p)(m, d)                                # and go there
            _release(d)
    except Exception:
        pass

@_on_vd_thread
def close_workspace(i=None):
    """Remove a desktop (the current one by default); its windows move to the one next to it, like Task View."""
    try:
        m = _vdm()
        ds = _desktops(m)
        if len(ds) > 1:
            w = workspaces()
            k = w["current"] if i is None else int(i)
            fb = ds[k - 1] if k > 0 else ds[1]
            _fn(m, 13, ctypes.c_void_p, ctypes.c_void_p)(m, ds[k], fb)       # RemoveDesktop(desktop, fallback)
        for d in ds:
            _release(d)
    except Exception:
        pass


# ----------------------------------------------------------------- background apps (what the tray icons are)
SYSTEM_EXES = {"amdrsserv.exe", "espresso.exe", "seelen-ui.exe", "slu-service.exe", "rainmeter.exe", "msedgewebview2.exe", "crashpad_handler.exe",
               "conhost.exe", "python.exe", "pythonw.exe", "py.exe", "explorer.exe", "dllhost.exe", "runtimebroker.exe",
               "svchost.exe", "sihost.exe", "ctfmon.exe", "taskhostw.exe", "textinputhost.exe", "searchhost.exe",
               "startmenuexperiencehost.exe", "shellexperiencehost.exe", "smartscreen.exe", "securityhealthsystray.exe",
               "applicationframehost.exe", "systemsettings.exe", "widgets.exe", "widgetservice.exe", "useroobebroker.exe",
               "phoneexperiencehost.exe", "lockapp.exe", "backgroundtaskhost.exe", "wudfhost.exe", "fontdrvhost.exe",
               "audiodg.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "bash.exe", "git.exe", "node.exe", "claude.exe",
               "windowsterminal.exe", "openconsole.exe", "nvcontainer.exe", "atieclxx.exe", "amdrssrcext.exe",
               "crossdeviceresume.exe", "msedge.exe", "identity_helper.exe", "gamebar.exe", "gamebarftserver.exe",
               "microsoftstartfeedprovider.exe", "widgetboard.exe", "tabtip.exe", "mousocoreworker.exe", "werfault.exe"}
NAMES = {"steam": "Steam", "steamwebhelper": "Steam", "discord": "Discord", "spotify": "Spotify", "onedrive": "OneDrive",
         "radeonsoftware": "AMD Software", "parsecd": "Parsec", "parsec": "Parsec", "icue": "iCUE", "flow.launcher": "Flow Launcher",
         "quicklook": "QuickLook", "whatsapp": "WhatsApp", "epicgameslauncher": "Epic Games", "epicwebhelper": "Epic Games",
         "qbittorrent": "qBittorrent", "docker desktop": "Docker", "obs64": "OBS", "msi afterburner": "Afterburner",
         "proton vpn": "Proton VPN", "nordvpn": "NordVPN", "telegram": "Telegram", "teams": "Teams", "ms-teams": "Teams",
         "githubdesktop": "GitHub Desktop", "googledrivefs": "Google Drive", "dropbox": "Dropbox", "redragon": "Redragon"}

GENERIC = ("IME", "MSCTFIME UI", "GDI+ Hook Window Class", "CiceroUIWndFrame", ".NET-BroadcastEventWindow", "ATL:",
           "Windows.UI.Core.CoreWindow", "OleMainThreadWndClass", "tooltips_class32")

def _windows():
    """(pids with a visible titled window, pids owning some app window of their own, e.g. a tray icon's)."""
    shown, own = set(), set()
    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def cb(h, _):
        pid = W.DWORD(); user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if user32.IsWindowVisible(h) and user32.GetWindowTextLengthW(h):
            shown.add(pid.value)
        c = ctypes.create_unicode_buffer(96); user32.GetClassNameW(h, c, 96)
        if not c.value.startswith(GENERIC) and "ScreenChangeObserverWindow" not in c.value:
            own.add(pid.value)
        return True
    user32.EnumWindows(cb, 0)
    return shown, own

def describe(path):
    """An exe's own product description ('Steam', 'iCUE'...), or '' when it has none."""
    try:
        v = ctypes.windll.version
        n = v.GetFileVersionInfoSizeW(path, None)
        if not n:
            return ""
        buf = ctypes.create_string_buffer(n)
        if not v.GetFileVersionInfoW(path, 0, n, buf):
            return ""
        p, ln = ctypes.c_void_p(), W.UINT()
        if not v.VerQueryValueW(buf, r"\VarFileInfo\Translation", ctypes.byref(p), ctypes.byref(ln)) or ln.value < 4:
            return ""
        lang, cp = ctypes.cast(p, ctypes.POINTER(ctypes.c_uint16))[0], ctypes.cast(p, ctypes.POINTER(ctypes.c_uint16))[1]
        for key in ("FileDescription", "ProductName"):
            if v.VerQueryValueW(buf, rf"\StringFileInfo\{lang:04x}{cp:04x}\{key}", ctypes.byref(p), ctypes.byref(ln)) and ln.value > 1:
                t = ctypes.wstring_at(p, ln.value - 1).strip()
                if t:
                    return t
    except Exception:
        pass
    return ""

def background_apps():
    """Apps running in the background (no window open), once each: [{'id': exe name, 'name', 'path', 'count'}].
    These are what sit behind the tray icons. Windows' own processes and Espresso's pieces are left out."""
    import psutil
    me = os.getlogin().lower() if hasattr(os, "getlogin") else ""
    shown, own = _windows()
    groups = {}
    for p in psutil.process_iter(["pid", "name", "exe", "username"]):
        try:
            n = (p.info["name"] or "").lower()
            exe = p.info["exe"] or ""
            if not exe or n in SYSTEM_EXES or exe.lower().startswith(os.environ.get("SystemRoot", "C:/Windows").lower()):
                continue
            if me and me not in (p.info["username"] or "").lower():
                continue
            g = groups.setdefault(n, {"id": n, "path": exe, "pids": [], "shown": False, "own": False})
            g["pids"].append(p.info["pid"])
            g["shown"] |= p.info["pid"] in shown
            g["own"] |= p.info["pid"] in own
        except Exception:
            pass
    out = []
    for n, g in groups.items():
        if g["shown"] or not g["own"]:
            continue        # has a window (an open app), or no window of its own at all (a helper, not a tray app)
        base = os.path.splitext(n)[0]
        name = NAMES.get(base) or describe(g["path"])[:32] or base.replace("_", " ").replace("-", " ").strip().title()
        out.append({"id": n, "name": name, "path": g["path"], "count": len(g["pids"])})
    out.sort(key=lambda a: a["name"].lower())
    return out

def quit_app(exe_name):
    """Ask every process of this app to close (like its tray menu's Quit), then end what's left after 2 s."""
    import psutil
    procs = [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == exe_name.lower()]
    pids = {p.pid for p in procs}
    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def cb(h, _):
        pid = W.DWORD(); user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value in pids:
            user32.PostMessageW(h, 0x0010, 0, 0)            # WM_CLOSE
        return True
    user32.EnumWindows(cb, 0)
    gone, alive = psutil.wait_procs(procs, timeout=2)
    for p in alive:
        try:
            p.terminate()
        except Exception:
            pass
    return True
