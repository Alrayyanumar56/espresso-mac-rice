"""Espresso Dashboard: a frosted-glass panel that drops down from the top bar.

Click the clock in the top bar (or press Ctrl+Alt+D) to open it; click anywhere else or press Esc to close it.
Three tabs:
- Home: weather, you and your PC, a big clock, this month, CPU / memory / disk, and the music player.
- Media: the song with a seek bar and its synced lyrics.
- System: live CPU and memory graphs, your drives and a few quick actions.
It lives in the media helper (`Espresso.exe --media`) and shares its browser engine with the dock's music card,
so it costs almost no extra memory. Nothing is polled while it's closed.
"""
import base64, ctypes, ctypes.wintypes as W, datetime, json, os, re, subprocess, sys, threading, time, urllib.request, winreg

TITLE = "Espresso Dashboard"
DW, DH = 980, 548                     # logical size of the panel
HOTKEY = (0x0002 | 0x0001, 0x44)      # Ctrl+Alt + D

user32 = ctypes.WinDLL("user32")      # own copy: argtypes set here stay here
kernel32 = ctypes.WinDLL("kernel32")
dwm = ctypes.WinDLL("dwmapi")
gdi32 = ctypes.WinDLL("gdi32")
gdi32.CreateRectRgn.restype = W.HANDLE
user32.SetWindowRgn.argtypes = [W.HWND, W.HANDLE, W.BOOL]
user32.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
user32.FindWindowW.restype = W.HWND
user32.GetForegroundWindow.restype = W.HWND
user32.SetForegroundWindow.argtypes = [W.HWND]
user32.MonitorFromPoint.restype = W.HANDLE
user32.GetMonitorInfoW.argtypes = [W.HANDLE, ctypes.c_void_p]

# ----------------------------------------------------------------- data
class _FT(ctypes.Structure):
    _fields_ = [("lo", W.DWORD), ("hi", W.DWORD)]

class _MEM(ctypes.Structure):
    _fields_ = [("len", W.DWORD), ("load", W.DWORD), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                ("tpage", ctypes.c_ulonglong), ("apage", ctypes.c_ulonglong), ("tvirt", ctypes.c_ulonglong),
                ("avirt", ctypes.c_ulonglong), ("aext", ctypes.c_ulonglong)]

class Stats:
    """CPU, memory and drives. CPU and memory are sampled every 2 s in the background (two cheap system calls)
    so the System tab's graphs already show the last two minutes when it's opened."""
    def __init__(self):
        self.prev, self.cpu_hist, self.ram_hist, self.last = None, [], [], (0.0, 0)
        threading.Thread(target=self._sample, daemon=True).start()

    def _sample(self):
        while True:
            m = _MEM(); m.len = ctypes.sizeof(_MEM); kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            cpu = self.cpu()
            self.last = (cpu, m.load)
            for hist, val in ((self.cpu_hist, cpu), (self.ram_hist, m.load)):
                hist.append(round(val, 1)); del hist[:-60]
            time.sleep(2)

    def cpu(self):
        idle, kern, usr = _FT(), _FT(), _FT()
        kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(usr))
        v = lambda f: (f.hi << 32) | f.lo
        now = (v(idle), v(kern), v(usr))
        pct = 0.0
        if self.prev:
            di, dk, du = (a - b for a, b in zip(now, self.prev))
            busy = dk + du - di
            pct = max(0.0, min(100.0, 100.0 * busy / (dk + du))) if dk + du else 0.0
        self.prev = now
        return pct

    def snapshot(self):
        m = _MEM(); m.len = ctypes.sizeof(_MEM); kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        cpu = self.last[0]
        return {"cpu": round(cpu), "ram": m.load, "ram_used": (m.total - m.avail) / 2**30, "ram_total": m.total / 2**30,
                "cpu_hist": self.cpu_hist, "ram_hist": self.ram_hist, "disks": disks(),
                "uptime": kernel32.GetTickCount64() // 1000 if hasattr(kernel32, "GetTickCount64") else 0}

kernel32.GetTickCount64.restype = ctypes.c_ulonglong

def disks():
    out = []
    mask = kernel32.GetLogicalDrives()
    for i in range(26):
        if not mask & (1 << i):
            continue
        root = f"{chr(65 + i)}:\\"
        if kernel32.GetDriveTypeW(root) != 3:          # fixed drives only
            continue
        free, total = ctypes.c_ulonglong(), ctypes.c_ulonglong()
        if kernel32.GetDiskFreeSpaceExW(root, None, ctypes.byref(total), ctypes.byref(free)) and total.value:
            out.append({"name": root[:2], "used": (total.value - free.value) / 2**30, "total": total.value / 2**30,
                        "pct": round(100 * (total.value - free.value) / total.value)})
    return out

_weather = {"at": 0, "data": None, "busy": False}

def weather():
    """Weather from wttr.in (no account; it guesses the place from your connection). Cached 20 minutes."""
    if time.time() - _weather["at"] > 1200 and not _weather["busy"]:
        _weather["busy"] = True
        def fetch():
            try:
                req = urllib.request.Request("https://wttr.in/?format=j1", headers={"User-Agent": "curl/8"})
                j = json.loads(urllib.request.urlopen(req, timeout=8).read())
                c, day = j["current_condition"][0], j["weather"][0]
                area = j.get("nearest_area", [{}])[0]
                _weather["data"] = {"temp": int(c["temp_C"]), "feels": int(c["FeelsLikeC"]), "desc": c["weatherDesc"][0]["value"].strip(),
                                    "code": int(c["weatherCode"]), "hum": int(c["humidity"]), "hi": int(day["maxtempC"]),
                                    "lo": int(day["mintempC"]), "place": (area.get("areaName") or [{}])[0].get("value", "")}
                _weather["at"] = time.time()
            except Exception:
                _weather["at"] = time.time() - 1200 + 120      # offline: try again in two minutes
            finally:
                _weather["busy"] = False
        threading.Thread(target=fetch, daemon=True).start()
    return _weather["data"]

def windows_name():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
            q = lambda n: winreg.QueryValueEx(k, n)[0]
            name, build = q("ProductName"), int(q("CurrentBuildNumber"))
            try:
                ver = q("DisplayVersion")
            except OSError:
                ver = ""
        if build >= 22000:                    # Windows 11 still calls itself "Windows 10" here
            name = name.replace("Windows 10", "Windows 11")
        return f"{name} {ver}".strip()
    except OSError:
        return "Windows"

def display_name():
    n = ctypes.c_ulong(256); b = ctypes.create_unicode_buffer(256)
    try:
        if ctypes.windll.secur32.GetUserNameExW(3, b, ctypes.byref(n)) and b.value.strip():   # NameDisplay
            return b.value.strip()
    except Exception:
        pass
    return os.environ.get("USERNAME", "You")

def avatar():
    """Your Windows account picture as a data URL ('' when there isn't one)."""
    try:
        sid = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True,
                             creationflags=0x08000000, timeout=5).stdout.strip().split(",")[-1].strip('"')
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\AccountPicture\Users\{sid}") as k:
            for size in ("Image240", "Image192", "Image448", "Image96"):
                try:
                    p = winreg.QueryValueEx(k, size)[0]
                    if os.path.exists(p):
                        return "data:image/png;base64," + base64.b64encode(open(p, "rb").read()).decode()
                except OSError:
                    continue
    except Exception:
        pass
    return ""

# ----------------------------------------------------------------- how loud it is (for the visualiser and the cat)
class _GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]
    def __init__(self, s):
        import uuid
        u = uuid.UUID(s); super().__init__(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))

class Meter:
    """The speakers' peak level (Windows' own meter, the one the volume flyout shows), sampled ~30 times a second
    only while the dashboard is open."""
    def __init__(self):
        self.levels, self.want = [0.0] * 48, 0.0
        threading.Thread(target=self._run, daemon=True).start()

    def _open(self):
        ole = ctypes.windll.ole32
        ole.CoInitializeEx(None, 0)
        enum = ctypes.c_void_p()
        if ole.CoCreateInstance(ctypes.byref(_GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 1,
                                ctypes.byref(_GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")), ctypes.byref(enum)):
            return None
        dev = ctypes.c_void_p()
        f = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))
        vt = ctypes.cast(ctypes.cast(enum, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        if f(vt[4])(enum, 0, 1, ctypes.byref(dev)):              # GetDefaultAudioEndpoint(eRender, eMultimedia)
            return None
        meter = ctypes.c_void_p()
        g = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_GUID), ctypes.c_uint, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        vt = ctypes.cast(ctypes.cast(dev, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        if g(vt[3])(dev, ctypes.byref(_GUID("C02216F6-8C67-4B5B-9D00-D008E73E0064")), 23, None, ctypes.byref(meter)):   # Activate
            return None
        return meter

    def _run(self):
        meter, opened = None, 0.0
        peak = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_float))
        while True:
            if time.time() > self.want:                     # nobody looking: sleep
                time.sleep(0.25); continue
            if meter is None or time.time() - opened > 30:  # re-open now and then: the default speakers may change
                try:
                    meter, opened = self._open(), time.time()
                except Exception:
                    meter = None
            v = ctypes.c_float(0)
            try:
                if meter:
                    vt = ctypes.cast(ctypes.cast(meter, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
                    peak(vt[3])(meter, ctypes.byref(v))
            except Exception:
                meter = None
            self.levels = self.levels[1:] + [round(min(1.0, v.value ** 0.7), 3)]
            time.sleep(1 / 30)

    def read(self):
        self.want = time.time() + 1.5
        return self.levels

# ----------------------------------------------------------------- the top bar's clock (click it to open)
class Clock:
    """Where the clock sits in each top bar (UI Automation), re-read now and then while the cursor is up there."""
    def __init__(self):
        import clr
        from System import IntPtr
        for asm in ("UIAutomationTypes", "UIAutomationClient"):
            clr.AddReference(f"{asm}, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35")
        from System.Windows.Automation import AutomationElement as AE, TreeScope, PropertyCondition, ControlType
        self.AE, self.TS, self.PC, self.CT, self.Ptr = AE, TreeScope, PropertyCondition, ControlType, IntPtr
        self.bars, self.rects, self.read = [], [], 0.0

    def bar_windows(self):
        out = []
        @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
        def cb(h, _):
            t = ctypes.create_unicode_buffer(32); user32.GetWindowTextW(h, t, 32)
            if t.value == "Fancy Toolbar" and user32.IsWindowVisible(h):
                r = W.RECT(); user32.GetWindowRect(h, ctypes.byref(r)); out.append((h, (r.left, r.top, r.right, r.bottom)))
            return True
        user32.EnumWindows(cb, 0)
        return out

    def in_bar(self, pt):
        return any(r[0] <= pt[0] < r[2] and r[1] <= pt[1] < r[3] for _, r in self.bars)

    def refresh(self, pt):
        if time.time() - self.read < 3:
            return
        self.read = time.time()
        try:
            self.bars = self.bar_windows()
            rects = []
            for h, _ in self.bars:
                d = self.AE.FromHandle(self.Ptr(int(h)))
                for t in d.FindAll(self.TS.Descendants, self.PC(self.AE.ControlTypeProperty, self.CT.Text)):
                    if re.search(r"\b\d{1,2}:\d{2}\b", t.Current.Name or ""):
                        q = t.Current.BoundingRectangle
                        rects.append((int(q.X) - 10, int(q.Y) - 6, int(q.X + q.Width) + 10, int(q.Y + q.Height) + 6))
            self.rects = rects
        except Exception:
            pass

    def hit(self, pt):
        return any(r[0] <= pt[0] < r[2] and r[1] <= pt[1] < r[3] for r in self.rects)

# ----------------------------------------------------------------- the window
class _MARGINS(ctypes.Structure):
    _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]

class Dash:
    def __init__(self, media, lyrics, colors):
        self.m, self.ly, self.colors = media, lyrics, colors
        self.win, self.hwnd, self.visible, self.style, self.shown_at, self.hidden_at = None, None, False, None, 0.0, 0.0
        self.shell, self.drop, self.lock = None, None, threading.RLock()
        self.warmed_at = time.time() - 1800 + 8     # first warm-up 8 s after start, then every 30 min (off screen)
        self.stats = Stats()
        self.meter = Meter()
        threading.Thread(target=lambda: (time.sleep(3), weather()), daemon=True).start()   # ready before it's first opened
        self.clock = None
        try:
            self.clock = Clock()
        except Exception:
            pass
        threading.Thread(target=self._hotkey, daemon=True).start()

    def _hotkey(self):
        if not user32.RegisterHotKey(None, 0xE5D, HOTKEY[0] | 0x4000, HOTKEY[1]):   # MOD_NOREPEAT
            return
        msg = W.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:            # WM_HOTKEY
                threading.Thread(target=self.toggle, daemon=True).start()

    def shell_on(self):
        try:
            import shell
            return shell.enabled() and self.shell is not None and self.shell.on
        except Exception:
            return False

    def apply_style(self, attached):
        """Mac look: Windows 11's frosted acrylic with rounded corners. Shell look: a solid paper panel with
        square corners (it grows out of the frame; layered pieces round its bottom corners)."""
        if not self.hwnd:
            return
        # the frame attributes are re-applied on every open: Windows resets the backdrop to its default (solid
        # grey while inactive) after the screens sleep or the theme changes, so caching them left a grey panel
        try:
            if self.style == attached:
                raise StopIteration
            from System.Drawing import Color
            from System import Action
            f = self.win.native
            col = Color.FromArgb(*self.shell.pal["paper"]) if attached and self.shell and self.shell.pal else Color.Black
            f.Invoke(Action(lambda: setattr(f, "BackColor", col)))   # black = let the glass show through
        except StopIteration:
            pass
        except Exception:
            pass
        m = _MARGINS(0, 0, 0, 0) if attached else _MARGINS(-1, -1, -1, -1)
        dwm.DwmExtendFrameIntoClientArea(self.hwnd, ctypes.byref(m))
        attrs = ((20, 0), (33, 1), (34, 0xFFFFFFFE), (38, 1)) if attached else ((20, 1), (33, 2), (34, 0xFFFFFFFE), (38, 3))
        for attr, val in attrs:     # dark mode, corners (1 square / 2 round), no rim, backdrop (1 none / 3 acrylic)
            v = ctypes.c_uint(val)
            dwm.DwmSetWindowAttribute(self.hwnd, attr, ctypes.byref(v), 4)
        GWL_EXSTYLE = -20      # no taskbar button / Alt+Tab entry
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, (user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE) | 0x80) & ~0x40000)
        self.style = attached

    def monitor(self):
        pt = W.POINT(); user32.GetCursorPos(ctypes.byref(pt))
        class MI(ctypes.Structure):
            _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD)]
        mi = MI(); mi.cbSize = ctypes.sizeof(MI)
        mon = user32.MonitorFromPoint(pt, 2); user32.GetMonitorInfoW(mon, ctypes.byref(mi))
        dx, dy = ctypes.c_uint(), ctypes.c_uint()
        try:
            ctypes.windll.shcore.GetDpiForMonitor(mon, 0, ctypes.byref(dx), ctypes.byref(dy)); s = dx.value / 96
        except Exception:
            s = 1.0
        r = mi.rcMonitor
        return (r.left, r.top, r.right, r.bottom), pt, s, bool(mi.dwFlags & 1)

    def place(self):
        (l, t, r, b), pt, s, _ = self.monitor()
        bar = next((bb for _, bb in (self.clock.bars if self.clock else []) if bb[0] <= pt.x < bb[2]), None)
        w, h = round(DW * s), round(DH * s)
        x = l + (r - l - w) // 2
        y = (bar[3] if bar else t + round(36 * s)) + round(10 * s)
        user32.SetWindowPos(self.hwnd, W.HWND(-1), x, y - round(22 * s), w, h, 0x0010)   # topmost, a little above
        return x, y, w, h

    def glide(self, x, y, w, h, opening):
        """Mac look: the frosted panel glides the last few pixels into place (or away), one step per refresh."""
        import shell
        dist, dur = round(22 * (h / DH)), (0.42 if opening else 0.2)
        ease = shell.EMPHASIZED_IN if opening else shell.EMPHASIZED_OUT
        t0 = time.perf_counter()
        while True:
            k = min(1.0, (time.perf_counter() - t0) / dur)
            off = round(dist * (1 - ease(k))) if opening else round(dist * ease(k))
            user32.SetWindowPos(self.hwnd, None, x, y - off, 0, 0, 0x0001 | 0x0004 | 0x0010)
            if k >= 1:
                break
            shell.dwm.DwmFlush()

    def show(self, tab=""):
        with self.lock:
            if not self.hwnd:
                self.hwnd = user32.FindWindowW(None, TITLE)
            if not self.hwnd:
                return
            attached = self.shell_on()
            self.apply_style(attached)
            self.visible = True
            self.shown_at = time.time()
            js = f"window.opening && opening({json.dumps(tab)}, {'true' if attached else 'false'})"
            if attached:
                import shell
                mon, pt, s, primary = self.monitor()
                w, h = round(DW * s), round(DH * s)
                self.drop = self.drop or shell.Drop(self.shell, self.hwnd)
                self.drop.prepare((mon, None, primary, s), w, h)     # in place and fully clipped before it appears
                # show it straight away (the window library's show() waits for its UI thread) and let the page
                # wake up while the panel is already growing: no pause between the click and the motion
                t0 = time.perf_counter()
                self.ensure_shown()                           # never really hidden after the first time (see park)
                t1 = time.perf_counter()
                self._wake(js)                                # wake the page while it's still clipped to nothing:
                t2 = time.perf_counter()                      # its first busy frame mustn't land mid-motion
                user32.SetForegroundWindow(self.hwnd)
                shell.dwm.DwmFlush()
                self.timing = (round((t1 - t0) * 1000), round((t2 - t1) * 1000))
                self.drop.run(True, (mon, None, primary, s), w, h)
                if os.environ.get("ESP_TRACE"):
                    with open(os.path.join(os.environ["TEMP"], "drop-trace.txt"), "a") as f:
                        f.write("show ms, wake ms: " + repr(self.timing) + chr(10))
            else:
                # the glass and the page need a moment for their first frame: until then it's shown clipped to
                # one pixel (still drawing, so nothing pauses), otherwise a flat grey box flashes. Clipped first,
                # then moved on screen.
                import shell
                user32.SetWindowRgn(self.hwnd, gdi32.CreateRectRgn(0, 0, 1, 1), False)
                x, y, w, h = self.place()
                self.ensure_shown()
                self._wake(js)
                time.sleep(0.07)
                for _ in range(2):
                    shell.dwm.DwmFlush()
                user32.SetWindowRgn(self.hwnd, None, True)           # whole again (round glass corners come back)
                user32.SetForegroundWindow(self.hwnd)
                self.glide(x, y, w, h, True)

    def park(self):
        """'Closed' = still shown, but far off every screen. A hidden window makes Windows pause its page (waking it
        took 300-500 ms: a grey box, then content), and a window clipped to nothing on screen still showed any glass
        or Mica backdrop Windows gave it as a grey box. Off screen it keeps drawing and nobody can see anything."""
        user32.SetWindowRgn(self.hwnd, None, True)
        no_backdrop(self.hwnd)
        vx = user32.GetSystemMetrics(76)                          # SM_XVIRTUALSCREEN: left of all screens
        user32.SetWindowPos(self.hwnd, None, vx - 6000, -6000, 0, 0, 0x0001 | 0x0004 | 0x0010)
        self.parked = True

    def offscreen(self):
        r = W.RECT(); user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        return r.right < user32.GetSystemMetrics(76) or r.bottom < user32.GetSystemMetrics(77)

    def warm(self):
        """Let the page draw itself once while it's parked off screen, so the first open isn't an empty panel."""
        with self.lock:
            if self.visible or not getattr(self, "parked", False):
                return
            self.warmed_at, self.warming = time.time(), True
            self._wake(f"window.opening && opening('', {'true' if self.shell_on() else 'false'})")
        time.sleep(1.6)
        with self.lock:
            self.warming = False
            if not self.visible:
                self._wake("window.closing && closing()")

    def unclipped(self):
        """True when the parked panel has area again (the window lost its empty region)."""
        rg = gdi32.CreateRectRgn(0, 0, 0, 0)
        try:
            return user32.GetWindowRgn(self.hwnd, rg) != 1      # 1 = NULLREGION: still clipped to nothing
        finally:
            gdi32.DeleteObject(rg)

    def ensure_shown(self):
        if not getattr(self, "parked", False) or not user32.IsWindowVisible(self.hwnd):
            self.win.show()
        self.parked = False

    def _wake(self, js):
        try:
            self.win.evaluate_js(js)
        except Exception:
            pass

    def hide(self):
        with self.lock:
            if not self.visible:
                return
            self.visible, self.hidden_at = False, time.time()
            try:
                self.win.evaluate_js("window.closing && closing()")
            except Exception:
                pass
            if self.style and self.drop:
                mon, pt, s, primary = self.monitor()
                r = W.RECT(); user32.GetWindowRect(self.hwnd, ctypes.byref(r))
                self.drop.run(False, (mon, None, primary, s), r.right - r.left, r.bottom - r.top, dur=0.2)
            else:
                r = W.RECT(); user32.GetWindowRect(self.hwnd, ctypes.byref(r))
                self.glide(r.left, r.top, r.right - r.left, r.bottom - r.top, False)   # glides up as it fades
            if not self.visible:
                self.park()
            self.hidden_at = time.time()

    def hover(self, pt):
        """Shell look: rest the mouse on the frame's top edge above where the panel lives and it slides down;
        move away from it and it goes back up. Returns True while the cursor is near the top (faster polling)."""
        if not self.shell_on() or (self.shell and self.shell.busy()):
            return False
        import shell
        now = time.time()
        if now - getattr(self, "_mons_at", 0) > 2:
            self._mons, self._mons_at = shell.monitors(), now
        mon = next((m for m in self._mons if m[0][0] <= pt[0] < m[0][2] and m[0][1] <= pt[1] < m[0][3]), None)
        if not mon:
            return False
        il, it, ir, ib = shell.inner(mon)
        s = mon[3]
        w, h = round(DW * s), round(DH * s)
        x0 = il + (ir - il - w) // 2
        if not self.visible:
            if mon[0][1] <= pt[1] <= it + 1 and x0 <= pt[0] < x0 + w:
                self._edge_since = getattr(self, "_edge_since", None) or now
                if now - self._edge_since > 0.1 and now - self.hidden_at > 0.4 and now - getattr(self, "_hover_fired", 0) > 1:
                    self._hover_fired, self.by_hover, self._left_since = now, True, None
                    threading.Thread(target=self.show, daemon=True).start()
            else:
                self._edge_since = None
            return pt[1] < it + round(60 * s)
        if getattr(self, "by_hover", False):
            pad = round(10 * s)
            inside = x0 - pad <= pt[0] < x0 + w + pad and mon[0][1] <= pt[1] < it + h + pad
            if inside:
                self._left_since = None
            else:
                self._left_since = getattr(self, "_left_since", None) or now
                if now - self._left_since > 0.3:
                    self.by_hover, self._left_since = False, None
                    threading.Thread(target=self.hide, daemon=True).start()
            return True
        return False

    def toggle(self, tab=""):
        self.by_hover = False
        if self.visible:
            self.hide()
        else:
            self.show(tab)

    def open_tab(self, tab):
        """A sidebar tab button: switch tabs when the panel is open, open it on that tab when it isn't."""
        self.by_hover = False
        if self.visible:
            try:
                self.win.evaluate_js(f"go({json.dumps(tab)})")
            except Exception:
                pass
        else:
            self.show(tab)

    def poll(self, pt, pressed):
        """Called by the media helper's cursor loop: opens the panel when the top bar's clock is clicked."""
        if not self.visible and not getattr(self, "warming", False) and time.time() - self.hidden_at > 1                 and time.time() - getattr(self, "_guard", 0) > 1:
            self._guard = time.time()          # the transparent-window trick shows the panel after it loads: park it
            h = self.hwnd = self.hwnd or user32.FindWindowW(None, TITLE)
            if h and user32.IsIconic(h):             # "show desktop" (Win+D) minimised it: it would never open again
                user32.ShowWindow(h, 4); self.park()
            elif h and not user32.IsWindowVisible(h):  # something hid it: shown again (off screen), so it stays awake
                self.win.show(); self.park()
            elif h and (not getattr(self, "parked", False) or not self.offscreen()):
                self.park()                          # on screen while closed (screens waking, DPI changes...): away
            elif h and backdrop_on(h):
                no_backdrop(h)
            if h and time.time() - getattr(self, "warmed_at", 0) > 1800:
                self.warmed_at = time.time()
                threading.Thread(target=self.warm, daemon=True).start()
        hover = False
        try:
            hover = self.hover(pt)
        except Exception:
            pass
        c = self.clock
        if not c:
            return hover
        if not c.bars or c.in_bar(pt):
            c.refresh(pt)
        near = c.in_bar(pt) or hover
        if near and pressed and c.hit(pt):
            if self.visible or time.time() - self.hidden_at < 0.5:   # the click itself blurred and closed it
                threading.Thread(target=self.hide, daemon=True).start()
            else:
                threading.Thread(target=self.show, daemon=True).start()
        return near

def no_backdrop(hwnd):
    """No glass/Mica behind the window and no frame extended into it: nothing is drawn outside its region."""
    m = _MARGINS(0, 0, 0, 0)
    dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(m))
    v = ctypes.c_uint(1)                                    # DWMSBT_NONE
    dwm.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(v), 4)

def backdrop_on(hwnd):
    v = ctypes.c_uint(1)
    dwm.DwmGetWindowAttribute(hwnd, 38, ctypes.byref(v), 4)
    return v.value != 1

def keep_backdrop():
    """pywebview gives every window the Mica backdrop whenever any Windows setting changes in dark mode (the
    rice changes the wallpaper, accent and theme all the time). Mica ignores window regions, so the parked,
    clipped-to-nothing panel turned into a grey box over everything. Espresso's windows set their own."""
    try:
        from webview.platforms import winforms as wf
        F = wf.BrowserView.BrowserForm
        if not getattr(F, "_espresso_backdrop", False):
            F.update_title_bar_theme = lambda self: None
            F._espresso_backdrop = True
        return True
    except Exception:
        return False

class DashApi:
    """What the panel's page can ask for (pywebview js_api)."""
    def __init__(self, dash, card_api):
        self._d, self._c = dash, card_api
    def hide(self):
        if time.time() - self._d.shown_at > 0.3:          # ignore the focus flicker right as it opens
            threading.Thread(target=self._d.hide, daemon=True).start()
    def colors(self):
        if self._d.shell_on():
            import shell
            p = {k: shell.hexc(v) for k, v in (self._d.shell.pal or shell.palette()).items() if isinstance(v, tuple)}
            return {"hi": p["ink"], "soft": p["accent"], "cream": p["dim"], "ink": p["paper"], "deep": p["paper"], "mid": p["card2"],
                    "muted": p["accent2"], "warm": p["accent2"], "accent": p["accent"], "panel": p["card"], "paper": p["paper"]}
        return self._d.colors()
    def info(self):
        th = sys.modules["theme"]
        key = th.read(th.STATE).strip() if os.path.exists(th.STATE) else "espresso"
        title = th.THEMES.get(key, {}).get("title", key)
        c = getattr(self._d, "_info", None)
        if not c or time.time() - c[0] > 600:            # the picture and names hardly change: look them up rarely
            c = self._d._info = (time.time(), display_name(), avatar(), windows_name())
        return {"name": c[1], "avatar": c[2], "os": c[3], "theme": title}
    def weather(self):
        return weather()
    def stats(self):
        return self._d.stats.snapshot()
    def level(self):
        return self._d.meter.read()
    def state(self):
        return self._c.state()
    def art(self):
        return self._c.art()
    def toggle(self): self._c.toggle()
    def next(self): self._c.next()
    def prev(self): self._c.prev()
    def seek(self, sec): self._c.seek(sec)
    def open(self):
        self.hide(); self._c.open()
    def lyrics(self):
        try:
            ly = self._d.ly
            L = getattr(ly, "lines", None)
            st = self._d.m.now()
            if not st.get("active"):
                return {"lines": [], "idx": -1, "note": "Lyrics show up here while a song plays"}
            if not isinstance(L, list) or not L:
                return {"lines": [], "idx": -1, "note": "Finding the lyrics…" if L == "loading" else "No lyrics for this song"}
            lead = getattr(sys.modules.get("media"), "LEAD", 0.25)
            p = st["pos"] + lead + ly.nudge()
            i = max((n for n, (t, _) in enumerate(L) if t <= p), default=-1)
            return {"lines": [x or "♪" for _, x in L], "idx": i}
        except Exception:
            return {"lines": [], "idx": -1, "note": "No lyrics for this song"}
    def action(self, what):
        exe = sys.executable if getattr(sys, "frozen", False) else None
        if what == "studio" and exe:
            subprocess.Popen([exe], creationflags=0x00000008)
        elif what == "lock":
            user32.LockWorkStation()
        elif what == "settings":
            os.startfile("ms-settings:")
        elif what == "taskmgr":
            subprocess.Popen(["taskmgr.exe"])
        elif what == "sleep":
            self.hide(); time.sleep(0.5)
            ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
            return
        elif what in ("restart", "shutdown", "signout"):    # the page asks for a second click first
            flag = {"restart": "/r", "shutdown": "/s", "signout": "/l"}[what]
            subprocess.Popen(["shutdown", flag] + ([] if what == "signout" else ["/t", "0"]), creationflags=0x08000000)
        self.hide()

def palette():
    """The current theme's colours for the panel."""
    th = sys.modules["theme"]
    key = th.read(th.STATE).strip() if os.path.exists(th.STATE) else "espresso"
    T = th.Tint(th.THEMES.get(key, th.THEMES["espresso"]))
    names = dict(ink="0B0806", deep="1A120E", panel="2A1C15", mid="4E3424", warm="7A5238", muted="A47B55",
                 accent="C8A27A", soft="E6CBA8", cream="EADBC8", hi="F6EDE2")
    return {k: "#" + T.hex6(v) for k, v in names.items()}

def create(webview, media, lyrics, card_api):
    d = Dash(media, lyrics, palette)
    d.win = webview.create_window(TITLE, html=HTML, js_api=DashApi(d, card_api), width=DW, height=DH, frameless=True,
                                  easy_drag=False, resizable=False, on_top=True, hidden=True, focus=True,
                                  transparent=True, shadow=True)
    return d

HTML = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
:root{--ink:#0B0806;--deep:#1A120E;--panel:#2A1C15;--mid:#4E3424;--warm:#7A5238;--muted:#A47B55;--accent:#C8A27A;--soft:#E6CBA8;--cream:#EADBC8;--hi:#F6EDE2;
 --card:color-mix(in srgb,var(--hi) 7%,transparent);--card2:color-mix(in srgb,var(--hi) 11%,transparent);--line:color-mix(in srgb,var(--hi) 10%,transparent);
 --text:var(--hi);--dim:color-mix(in srgb,var(--cream) 62%,transparent);--ease:cubic-bezier(.32,.72,0,1);--spring:cubic-bezier(.34,1.4,.64,1);
 --emph:cubic-bezier(.2,0,0,1);--emph-out:cubic-bezier(.3,0,.8,.15)}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;overflow:hidden;background:transparent;color:var(--text);font-family:"Segoe UI Variable Text","Segoe UI",sans-serif;
 -webkit-font-smoothing:antialiased;user-select:none;-webkit-user-select:none;cursor:default}
#root{position:absolute;inset:0;padding:14px 18px 18px;background:linear-gradient(180deg,color-mix(in srgb,var(--deep) 62%,transparent),color-mix(in srgb,var(--ink) 74%,transparent));
 box-shadow:inset 0 1px 0 color-mix(in srgb,var(--hi) 22%,transparent),inset 0 0 0 1px color-mix(in srgb,var(--hi) 7%,transparent);
 transition:opacity .3s var(--emph),transform .46s var(--emph)}
#root.out{opacity:0;transform:translateY(-12px) scale(.975);transition:opacity .18s var(--emph-out),transform .24s var(--emph-out)}
body.asleep #root{display:none}          /* closed: nothing is drawn or animated (no CPU while hidden) */
body.shell #root{background:var(--paper);box-shadow:none;transition:opacity .34s var(--emph),transform .5s var(--emph)}
body.shell #root.out{opacity:0;transform:translateY(-34px);transition:opacity .2s var(--emph-out),transform .26s var(--emph-out)}
body.shell .card{background:color-mix(in srgb,var(--hi) 5%,transparent);box-shadow:none}
body.shell .card:hover{background:color-mix(in srgb,var(--hi) 8%,transparent)}
body.shell #ink{box-shadow:none}
body.shell #av{box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 25%,transparent)}
body.shell #disc{box-shadow:0 0 0 4px color-mix(in srgb,var(--hi) 6%,transparent),0 12px 26px -12px #0006}
body.shell #bigart{box-shadow:0 18px 40px -18px #0007}
body.shell #lyr{background:color-mix(in srgb,var(--hi) 5%,transparent)}
body.shell #cup{display:none}body:not(.shell) .cat{display:none}
.cat{width:118px;height:84px;margin-top:auto}
.cat .head{transform-origin:60px 70px;animation:breathe 3.2s ease-in-out infinite}
body.playing .cat .head{animation:bob .42s ease-in-out infinite alternate;translate:0 calc(var(--beat,0) * -5px)}
body.playing .cat .pawl,body.playing .cat .pawr{translate:0 calc(var(--beat,0) * -4px)}
.cat .pawl,.cat .pawr{transform-origin:center;transition:transform .1s}
body.playing .cat .pawl{animation:tap .42s ease-in-out infinite alternate}
body.playing .cat .pawr{animation:tap .42s ease-in-out infinite alternate-reverse}
.cat .tail{transform-origin:96px 66px;animation:tail 2.4s ease-in-out infinite}
body.playing .cat .tail{animation-duration:.84s}
.cat .eyes{transform-origin:60px 44px;animation:blink 4.6s infinite}
.cat .notes{opacity:0}body.playing .cat .notes{opacity:1}
.cat .notes path{fill:var(--accent);animation:note 1.7s ease-out infinite}.cat .notes path:nth-child(2){animation-delay:.85s}
@keyframes breathe{0%,100%{transform:translateY(0)}50%{transform:translateY(1.2px)}}
@keyframes bob{from{transform:translateY(0) rotate(-3deg)}to{transform:translateY(-2px) rotate(3deg)}}
@keyframes tap{from{transform:translateY(0)}to{transform:translateY(-6px)}}
@keyframes tail{0%,100%{transform:rotate(0)}50%{transform:rotate(-14deg)}}
@keyframes blink{0%,92%,100%{transform:scaleY(1)}95%{transform:scaleY(.1)}}
@keyframes note{0%{opacity:0;transform:translate(0,6px)}25%{opacity:1}100%{opacity:0;transform:translate(8px,-16px)}}
/* tabs */
#tabs{display:flex;justify-content:center;gap:6px;position:relative;margin-bottom:12px}
.tab{all:unset;display:flex;align-items:center;gap:8px;padding:8px 18px 9px;border-radius:12px;color:var(--dim);font:600 13px "Segoe UI Variable Text";
 cursor:pointer;transition:color .2s,background .2s}
.tab svg{width:17px;height:17px;stroke:currentColor;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.tab:hover{background:var(--card);color:var(--text)}.tab.on{color:var(--text)}
#ink{position:absolute;bottom:-3px;height:3px;border-radius:3px;background:var(--accent);transition:left .5s var(--emph),width .5s var(--emph);
 box-shadow:0 0 10px color-mix(in srgb,var(--accent) 60%,transparent)}
.page{position:absolute;left:18px;right:18px;top:62px;bottom:18px;opacity:0;pointer-events:none;transform:translateX(40px);
 transition:opacity .28s var(--emph),transform .5s var(--emph)}
.page.before{transform:translateX(-40px)}
.page.on{opacity:1;transform:none;pointer-events:auto}
/* each card rises in, one after another (--i is its place in the page) */
.page>*{opacity:0;transform:translateY(14px) scale(.985);transition:opacity .2s var(--emph-out),transform .26s var(--emph-out),background .2s}
body.open .page.on>*{opacity:1;transform:none;transition:opacity .34s var(--emph) calc(var(--i,0) * 30ms + 30ms),transform .5s var(--emph) calc(var(--i,0) * 30ms + 30ms),background .2s}
.card{background:var(--card);border-radius:20px;box-shadow:inset 0 1px 0 color-mix(in srgb,var(--hi) 9%,transparent);padding:16px;position:relative;overflow:hidden;
 transition:background .2s}
.card:hover{background:var(--card2)}
.lbl{font:600 10.5px "Segoe UI Variable Text";letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
/* home grid */
#home{display:grid;grid-template-columns:200px 1fr 132px 236px;grid-template-rows:132px 1fr;gap:12px}
#wx{display:flex;align-items:center;gap:14px}
#wx svg{width:58px;height:58px;flex:none;stroke:var(--accent);fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
#wxt{font:600 32px "Segoe UI Variable Display";line-height:1;color:var(--soft)}#wxd{font-size:12.5px;color:var(--dim);margin-top:5px}
#wxp{font-size:11px;color:var(--muted);margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:110px}
#me{grid-column:2/4;display:flex;align-items:center;gap:18px}
#av{width:92px;height:92px;border-radius:50%;flex:none;background:var(--mid) center/cover;display:grid;place-items:center;font:600 36px "Segoe UI Variable Display";color:var(--soft);
 box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 35%,transparent),0 8px 22px -8px #000}
#me .rows{display:grid;gap:9px;min-width:0}
.row{display:flex;align-items:center;gap:10px;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row svg{width:16px;height:16px;flex:none;stroke:var(--accent);fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
#hello{font:600 19px "Segoe UI Variable Display";color:var(--soft)}
#mus{grid-row:1/3;grid-column:4;display:flex;flex-direction:column;align-items:center;text-align:center;padding:18px 16px 12px}
.noart{background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23ffffff55' stroke-width='1.4' stroke-linecap='round'><path d='M9 18V5l12-2v13'/><circle cx='6' cy='18' r='3'/><circle cx='18' cy='16' r='3'/></svg>")!important;background-size:38%!important;background-repeat:no-repeat!important;background-position:center!important}
#disc{width:142px;height:142px;border-radius:50%;background:var(--mid) center/cover;flex:none;position:relative;
 box-shadow:0 0 0 4px color-mix(in srgb,var(--hi) 8%,transparent),0 14px 30px -10px #000;animation:spin 24s linear infinite;animation-play-state:paused;cursor:pointer}
#disc::after{content:"";position:absolute;inset:46.5%;border-radius:50%;background:var(--deep);box-shadow:0 0 0 3px color-mix(in srgb,var(--hi) 20%,transparent)}
body.playing #disc{animation-play-state:running}
@keyframes spin{to{transform:rotate(360deg)}}
#mt{font:600 14.5px "Segoe UI Variable Display";margin-top:14px;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer}
#ma{font-size:12px;color:var(--dim);margin-top:3px;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ctl{display:flex;align-items:center;justify-content:center;gap:10px;margin-top:10px}
.ctl button{all:unset;display:grid;place-items:center;width:34px;height:34px;border-radius:50%;cursor:pointer;color:var(--soft);transition:background .15s,transform .12s}
.ctl button:hover{background:var(--card2)}.ctl button:active{transform:scale(.88)}
.ctl button.pp{width:42px;height:42px;background:var(--accent);color:var(--ink)}.ctl button.pp:hover{background:var(--soft)}
.ctl svg{width:18px;height:18px;fill:currentColor}
#cup{width:92px;height:74px;margin-top:auto}
#cup .body{transform-origin:50% 90%}
body.playing #cup .body{animation:bop .52s ease-in-out infinite alternate}
@keyframes bop{from{transform:translateY(0) rotate(-2deg)}to{transform:translateY(-3px) rotate(2deg)}}
#cup .steam path{stroke:var(--soft);stroke-width:2.4;fill:none;stroke-linecap:round;opacity:.0;animation:steam 2.6s ease-in-out infinite}
#cup .steam path:nth-child(2){animation-delay:.9s}#cup .steam path:nth-child(3){animation-delay:1.7s}
@keyframes steam{0%{opacity:0;transform:translateY(6px)}35%{opacity:.75}100%{opacity:0;transform:translateY(-10px)}}
#clk{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}
#hh,#mm{font:600 52px "Segoe UI Variable Display";line-height:1;color:var(--soft);font-variant-numeric:tabular-nums}
#dots{display:flex;gap:6px;margin:10px 0}#dots i{width:7px;height:7px;border-radius:50%;background:var(--accent)}
#day{margin-top:14px;font-size:13px;color:var(--dim)}
#cal{padding:14px 16px}
#calh{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:8px}#calh b{font:600 15px "Segoe UI Variable Display";color:var(--soft)}
#calg{display:grid;grid-template-columns:repeat(7,1fr);row-gap:4px;text-align:center;font-size:12.5px}
#calg .w{font-weight:700;color:var(--muted);font-size:11px;padding-bottom:4px}
#calg .d{height:27px;display:grid;place-items:center;border-radius:50%;width:27px;margin:auto}
#calg .x{color:color-mix(in srgb,var(--cream) 28%,transparent)}
#calg .t{background:var(--accent);color:var(--ink);font-weight:700;box-shadow:0 4px 14px -4px color-mix(in srgb,var(--accent) 80%,transparent)}
#res{display:flex;justify-content:space-around;align-items:flex-end;padding:16px 10px 12px}
.bar{display:flex;flex-direction:column;align-items:center;gap:8px;height:100%}
.bar .tube{flex:1;width:16px;border-radius:10px;background:color-mix(in srgb,var(--hi) 7%,transparent);position:relative;overflow:hidden}
.bar .fill{position:absolute;left:0;right:0;bottom:0;border-radius:10px;background:linear-gradient(0deg,var(--warm),var(--accent));transition:height .6s var(--ease)}
.bar svg{width:16px;height:16px;stroke:var(--accent);fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.bar small{font-size:10.5px;color:var(--dim);font-variant-numeric:tabular-nums}
/* media page */
#media{display:grid;grid-template-columns:300px 1fr;grid-template-rows:100%;gap:24px;align-items:stretch}
#media #mside{height:100%;min-height:0;padding-bottom:6px}
#ringwrap{position:relative;width:300px;height:300px;display:grid;place-items:center}
#ring{position:absolute;inset:0;width:300px;height:300px}
#bigart{width:196px;height:196px;border-radius:50%;background:var(--mid) center/cover;box-shadow:0 18px 40px -14px #000;cursor:pointer;
 animation:spin 30s linear infinite;animation-play-state:paused;position:relative}
body.playing #bigart{animation-play-state:running}
/* the cat sits up beside the song's title (shell look); the lyrics get the whole width below */
#mcat{position:absolute;top:-4px;right:6px;width:170px;height:124px;pointer-events:none}
#mcat .cat{width:170px;height:124px;margin:0}
body.shell #mt2,body.shell #ma2,body.shell #seek{margin-right:190px}
#chip{display:inline-flex;align-items:center;gap:7px;margin-top:12px;padding:6px 12px;border-radius:20px;background:color-mix(in srgb,var(--accent) 16%,transparent);
 font:600 12px "Segoe UI Variable Text";color:var(--accent);width:max-content;cursor:pointer}
#chip:empty{display:none}
#chip i{width:7px;height:7px;border-radius:50%;background:var(--accent)}
#mside{display:flex;flex-direction:column;min-width:0}
#mt2{font:600 24px "Segoe UI Variable Display";white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#ma2{font-size:14px;color:var(--dim);margin-top:4px}
#seek{display:flex;align-items:center;gap:12px;margin-top:16px;font-size:11.5px;color:var(--dim);font-variant-numeric:tabular-nums}
#sbar{flex:1;height:6px;border-radius:6px;background:color-mix(in srgb,var(--hi) 12%,transparent);position:relative;cursor:pointer}
#sbar .f{position:absolute;left:0;top:0;bottom:0;border-radius:6px;background:var(--accent)}
#sbar .k{position:absolute;top:50%;width:13px;height:13px;margin:-6.5px 0 0 -6.5px;border-radius:50%;background:var(--hi);box-shadow:0 2px 6px #0008;opacity:0;transition:opacity .15s}
#sbar:hover .k,#sbar.drag .k{opacity:1}
#media .ctl{justify-content:flex-start;margin-top:12px}
#lyr{flex:1;min-height:150px;margin-top:14px;border-radius:18px;background:var(--card);padding:14px 20px;overflow:hidden;position:relative;
 -webkit-mask-image:linear-gradient(180deg,transparent,#000 22%,#000 78%,transparent)}
#lyrin{transition:transform .45s var(--ease)}
#lyrin p{font:600 17px "Segoe UI Variable Display";color:color-mix(in srgb,var(--cream) 34%,transparent);padding:5px 0;transition:color .3s,transform .3s;transform-origin:0 50%}
#lyrin p.cur{color:var(--hi);transform:scale(1.04)}
#lyrnote{position:absolute;inset:0;display:grid;place-items:center;color:var(--dim);font-size:13px}
/* system page */
#sys{display:grid;grid-template-columns:1fr 1fr 250px;grid-template-rows:1fr 104px;gap:12px}
.graph{display:flex;flex-direction:column}
.graph .big{font:600 34px "Segoe UI Variable Display";color:var(--soft);margin-top:4px;font-variant-numeric:tabular-nums}
.graph .sub{font-size:12px;color:var(--dim)}
.graph svg{flex:1;width:100%;margin-top:8px}
#drives{grid-row:1/3;grid-column:3;display:flex;flex-direction:column;gap:12px}
.drv{display:grid;grid-template-columns:auto 1fr;align-items:baseline;row-gap:7px}.drv b{font:600 14px "Segoe UI Variable Display"}
.drv small{text-align:right;color:var(--dim);font-size:11.5px}.drv .tr{grid-column:1/3;margin-top:0}
.drv .tr{height:7px;border-radius:7px;background:color-mix(in srgb,var(--hi) 9%,transparent);margin-top:6px;overflow:hidden}
.drv .tr i{display:block;height:100%;border-radius:7px;background:linear-gradient(90deg,var(--warm),var(--accent))}
#acts{grid-column:1/3;display:grid;grid-template-columns:repeat(7,1fr);gap:8px;background:none;padding:0;box-shadow:none}
#acts button.warn svg{stroke:#C0503F}#acts button.sure{background:#C0503F;color:#fff}#acts button.sure svg{stroke:#fff}
body.shell #acts button{background:color-mix(in srgb,var(--hi) 5%,transparent)}body.shell #acts button:hover{background:color-mix(in srgb,var(--hi) 9%,transparent)}
#acts:hover{background:none}
#acts button{all:unset;cursor:pointer;border-radius:18px;background:var(--card);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:7px;
 font:600 12.5px "Segoe UI Variable Text";color:var(--dim);transition:background .15s,color .15s,transform .12s}
#acts button:hover{background:var(--card2);color:var(--text)}#acts button:active{transform:scale(.96)}
#acts svg{width:24px;height:24px;stroke:var(--accent);fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
#up{margin-top:auto;font-size:12px;color:var(--dim)}
</style></head><body>
<div id="root" class="out">
 <div id="tabs">
  <button class="tab on" data-p="home"><svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="9" rx="2"/><rect x="14" y="3" width="7" height="5" rx="2"/><rect x="14" y="12" width="7" height="9" rx="2"/><rect x="3" y="16" width="7" height="5" rx="2"/></svg>Home</button>
  <button class="tab" data-p="media"><svg viewBox="0 0 24 24"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>Media</button>
  <button class="tab" data-p="sys"><svg viewBox="0 0 24 24"><path d="M3 12h4l3-8 4 16 3-8h4"/></svg>System</button>
  <i id="ink"></i>
 </div>

 <div class="page on" id="home">
  <div class="card" id="wx"><svg id="wxi" viewBox="0 0 24 24"><path d="M9.5 6.2A4 4 0 0 1 16 9"/><path d="M9 3v1M3.5 9h1M5 5l.8.8"/><path d="M8 20h9a3.5 3.5 0 0 0 .4-7 5 5 0 0 0-9.6 1.3A2.9 2.9 0 0 0 8 20z"/></svg><div><div id="wxt">--°</div><div id="wxd">Looking outside…</div><div id="wxp"></div></div></div>
  <div class="card" id="me"><div id="av"></div><div class="rows">
   <div id="hello">Hello</div>
   <div class="row"><svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg><span id="os">Windows</span></div>
   <div class="row"><svg viewBox="0 0 24 24"><path d="M4 11h13v4a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z"/><path d="M17 12h1.5a2.5 2.5 0 0 1 0 5H17"/><path d="M8 4c0 2 2 2 2 4M12 4c0 2 2 2 2 4"/></svg><span id="th">Espresso</span></div>
   <div class="row"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg><span id="upt">up a moment</span></div></div></div>
  <div class="card" id="mus">
   <div id="disc" class="noart"></div><div id="mt">Nothing playing</div><div id="ma">Play something</div>
   <div class="ctl"><button id="pv"><svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9.5 12z"/></svg></button>
    <button class="pp" id="pp"><svg viewBox="0 0 24 24"><path class="ppi" d="M7 4.5v15l13-7.5z"/></svg></button>
    <button id="nx"><svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l10.5-7z"/></svg></button></div>
<svg class="cat" viewBox="0 0 120 86">
    <g class="notes"><path d="M97 22v-9l7-2v8a2.5 2.5 0 1 1-1.4-2.2V13.6l-4.2 1.2v8.6a2.5 2.5 0 1 1-1.4-2.2z"/><path d="M14 30v-8l6-1.6v7a2.3 2.3 0 1 1-1.3-2V22l-3.4.9v7.5a2.3 2.3 0 1 1-1.3-2z"/></g>
    <path class="tail" d="M92 66c12 0 18-8 16-18" stroke="var(--hi)" stroke-width="3" fill="none" stroke-linecap="round"/>
    <path d="M28 82c-2-14 6-26 32-26s34 12 32 26z" fill="#fff" stroke="var(--hi)" stroke-width="2.6" stroke-linejoin="round"/>
    <g class="head"><path d="M30 60c-4-12-2-26 4-34l-1-14 12 9c5-2 10-2 15-2s10 0 15 2l12-9-1 14c6 8 8 22 4 34-6 6-18 9-30 9s-24-3-30-9z" fill="#fff" stroke="var(--hi)" stroke-width="2.6" stroke-linejoin="round"/>
     <path d="M37 22l-1-7 6 5M83 22l1-7-6 5" fill="var(--accent2)" opacity=".55"/>
     <g class="eyes"><path d="M44 44q4-4 8 0M68 44q4-4 8 0" stroke="var(--hi)" stroke-width="2.6" fill="none" stroke-linecap="round"/></g>
     <path d="M57 51q3 3 6 0" stroke="var(--hi)" stroke-width="2.2" fill="none" stroke-linecap="round"/><path d="M59 48.5h2" stroke="var(--accent)" stroke-width="2.4" stroke-linecap="round"/>
     <ellipse cx="41" cy="52" rx="4.5" ry="2.6" fill="#F4A6A6" opacity=".7"/><ellipse cx="79" cy="52" rx="4.5" ry="2.6" fill="#F4A6A6" opacity=".7"/></g>
    <g class="pawl"><ellipse cx="44" cy="76" rx="8" ry="6" fill="#fff" stroke="var(--hi)" stroke-width="2.4"/></g>
    <g class="pawr"><ellipse cx="76" cy="76" rx="8" ry="6" fill="#fff" stroke="var(--hi)" stroke-width="2.4"/></g>
   </svg>
   <svg id="cup" viewBox="0 0 92 74"><g class="steam"><path d="M34 20c-4-5 4-8 0-14"/><path d="M46 20c-4-5 4-8 0-14"/><path d="M58 20c-4-5 4-8 0-14"/></g>
    <g class="body"><path d="M22 28h48v18a18 18 0 0 1-18 18H40a18 18 0 0 1-18-18z" fill="var(--soft)"/><path d="M70 33h4a7 7 0 0 1 0 14h-4" fill="none" stroke="var(--soft)" stroke-width="4"/>
    <ellipse cx="46" cy="29" rx="23" ry="4" fill="var(--warm)"/><circle cx="38" cy="44" r="2.4" fill="var(--ink)"/><circle cx="54" cy="44" r="2.4" fill="var(--ink)"/>
    <path d="M42 50q4 4 8 0" stroke="var(--ink)" stroke-width="2.2" fill="none" stroke-linecap="round"/><circle cx="33" cy="49" r="3" fill="var(--accent)" opacity=".5"/><circle cx="59" cy="49" r="3" fill="var(--accent)" opacity=".5"/></g></svg>
  </div>
  <div class="card" id="clk"><div id="hh">--</div><div id="dots"><i></i><i></i><i></i></div><div id="mm">--</div><div id="day"></div></div>
  <div class="card" id="cal"><div id="calh"><b id="calm"></b><span class="lbl" id="caly"></span></div><div id="calg"></div></div>
  <div class="card" id="res">
   <div class="bar"><div class="tube"><div class="fill" id="bcpu"></div></div><svg viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/></svg><small id="tcpu">0%</small></div>
   <div class="bar"><div class="tube"><div class="fill" id="bram"></div></div><svg viewBox="0 0 24 24"><rect x="3" y="7" width="18" height="10" rx="2"/><path d="M7 7v10M11 7v10M15 7v10"/></svg><small id="tram">0%</small></div>
   <div class="bar"><div class="tube"><div class="fill" id="bdsk"></div></div><svg viewBox="0 0 24 24"><ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg><small id="tdsk">0%</small></div>
  </div>
 </div>

 <div class="page" id="media">
  <div id="ringwrap"><canvas id="ring" width="600" height="600"></canvas><div id="bigart" class="noart"></div></div>
  <div id="mside"><div id="mt2">Nothing playing</div><div id="ma2">Play something in Spotify, a browser or any player</div>
   <div id="seek"><span id="cur">0:00</span><div id="sbar"><div class="f"></div><div class="k"></div></div><span id="dur">0:00</span></div>
   <div class="ctl"><button id="pv2"><svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9.5 12z"/></svg></button>
    <button class="pp" id="pp2"><svg viewBox="0 0 24 24"><path class="ppi" d="M7 4.5v15l13-7.5z"/></svg></button>
    <button id="nx2"><svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l10.5-7z"/></svg></button></div>
   <div id="chip"></div>
   <div id="lyr"><div id="lyrin"></div><div id="lyrnote"></div></div></div>
  <div id="mcat"><svg class="cat big" viewBox="0 0 120 86">
    <g class="notes"><path d="M97 22v-9l7-2v8a2.5 2.5 0 1 1-1.4-2.2V13.6l-4.2 1.2v8.6a2.5 2.5 0 1 1-1.4-2.2z"/><path d="M14 30v-8l6-1.6v7a2.3 2.3 0 1 1-1.3-2V22l-3.4.9v7.5a2.3 2.3 0 1 1-1.3-2z"/></g>
    <path class="tail" d="M92 66c12 0 18-8 16-18" stroke="var(--hi)" stroke-width="3" fill="none" stroke-linecap="round"/>
    <path d="M28 82c-2-14 6-26 32-26s34 12 32 26z" fill="#fff" stroke="var(--hi)" stroke-width="2.6" stroke-linejoin="round"/>
    <g class="head"><path d="M30 60c-4-12-2-26 4-34l-1-14 12 9c5-2 10-2 15-2s10 0 15 2l12-9-1 14c6 8 8 22 4 34-6 6-18 9-30 9s-24-3-30-9z" fill="#fff" stroke="var(--hi)" stroke-width="2.6" stroke-linejoin="round"/>
     <path d="M37 22l-1-7 6 5M83 22l1-7-6 5" fill="var(--accent2)" opacity=".55"/>
     <g class="eyes"><path d="M44 44q4-4 8 0M68 44q4-4 8 0" stroke="var(--hi)" stroke-width="2.6" fill="none" stroke-linecap="round"/></g>
     <path d="M57 51q3 3 6 0" stroke="var(--hi)" stroke-width="2.2" fill="none" stroke-linecap="round"/><path d="M59 48.5h2" stroke="var(--accent)" stroke-width="2.4" stroke-linecap="round"/>
     <ellipse cx="41" cy="52" rx="4.5" ry="2.6" fill="#F4A6A6" opacity=".7"/><ellipse cx="79" cy="52" rx="4.5" ry="2.6" fill="#F4A6A6" opacity=".7"/></g>
    <g class="pawl"><ellipse cx="44" cy="76" rx="8" ry="6" fill="#fff" stroke="var(--hi)" stroke-width="2.4"/></g>
    <g class="pawr"><ellipse cx="76" cy="76" rx="8" ry="6" fill="#fff" stroke="var(--hi)" stroke-width="2.4"/></g>
   </svg></div>
 </div>

 <div class="page" id="sys">
  <div class="card graph"><span class="lbl">Processor</span><div class="big" id="gcpu">0%</div><svg id="scpu" viewBox="0 0 300 80" preserveAspectRatio="none"></svg></div>
  <div class="card graph"><span class="lbl">Memory</span><div class="big" id="gram">0%</div><div class="sub" id="gramd"></div><svg id="sram" viewBox="0 0 300 80" preserveAspectRatio="none"></svg></div>
  <div class="card" id="drives"><span class="lbl">Drives</span><div id="drvs"></div><div id="up"></div></div>
  <div class="card" id="acts">
   <button data-a="studio"><svg viewBox="0 0 24 24"><path d="M4 11h13v4a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z"/><path d="M17 12h1.5a2.5 2.5 0 0 1 0 5H17"/><path d="M8 4c0 2 2 2 2 4M12 4c0 2 2 2 2 4"/></svg>Espresso Studio</button>
   <button data-a="taskmgr"><svg viewBox="0 0 24 24"><path d="M3 12h4l3-8 4 16 3-8h4"/></svg>Task Manager</button>
   <button data-a="settings"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 0 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 0 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 0 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 0 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>Settings</button>
   <button data-a="lock"><svg viewBox="0 0 24 24"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>Lock</button>
   <button data-a="sleep"><svg viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>Sleep</button>
   <button data-a="restart" class="warn" data-sure="Click again"><svg viewBox="0 0 24 24"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/></svg>Restart</button>
   <button data-a="shutdown" class="warn" data-sure="Click again"><svg viewBox="0 0 24 24"><path d="M12 3v9"/><path d="M6.3 6.3a8 8 0 1 0 11.4 0"/></svg>Shut down</button>
  </div>
 </div>
</div>
<script>
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const PLAY="M7 4.5v15l13-7.5z",PAUSE="M6 4.5h4.2v15H6zM13.8 4.5H18v15h-4.2z";
let api=null,shown=false,page="home",st={active:false},t0=0,artKey=null,dragging=false,dragPos=0,timers=[],lyrKey=null;
const fmt=s=>{s=Math.max(0,Math.floor(s||0));const m=Math.floor(s/60),x=String(s%60).padStart(2,"0");return m+":"+x};
const pos=()=>dragging?dragPos:Math.min(st.dur||0,(st.pos||0)+(st.playing?(performance.now()-t0)/1000:0));
const WX={sun:'<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
 cloud:'<path d="M7 18h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.4 1.6A3.3 3.3 0 0 0 7 18z"/>',
 part:'<path d="M9.5 6.2A4 4 0 0 1 16 9"/><path d="M9 3v1M3.5 9h1M5 5l.8.8"/><path d="M8 20h9a3.5 3.5 0 0 0 .4-7 5 5 0 0 0-9.6 1.3A2.9 2.9 0 0 0 8 20z"/>',
 rain:'<path d="M7 15h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.4 1.6A3.3 3.3 0 0 0 7 15z"/><path d="M8 18l-1 3M12 18l-1 3M16 18l-1 3"/>',
 snow:'<path d="M7 15h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.4 1.6A3.3 3.3 0 0 0 7 15z"/><path d="M8 19h.01M12 21h.01M16 19h.01"/>',
 storm:'<path d="M7 15h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.4 1.6A3.3 3.3 0 0 0 7 15z"/><path d="M12 15l-2 4h4l-2 4"/>',
 fog:'<path d="M7 13h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.4 1.6A3.3 3.3 0 0 0 7 13z"/><path d="M4 17h16M6 21h12"/>'};
const wxKind=d=>{d=(d||"").toLowerCase();return /thunder/.test(d)?"storm":/snow|sleet|ice|blizzard/.test(d)?"snow":/rain|drizzle|shower/.test(d)?"rain":
 /mist|fog|haze|smok|dust|sand/.test(d)?"fog":/partly/.test(d)?"part":/cloud|overcast/.test(d)?"cloud":/sun|clear/.test(d)?"sun":"part"};
function every(fn,ms){fn();timers.push(setInterval(fn,ms))}
function stop(){timers.forEach(clearInterval);timers=[]}
async function colors(){try{const c=await api.colors();for(const k in c)document.documentElement.style.setProperty("--"+k,c[k])}catch(e){}}
function moveInk(){const b=$(".tab.on"),r=b.getBoundingClientRect(),p=$("#tabs").getBoundingClientRect();$("#ink").style.left=(r.left-p.left+18)+"px";$("#ink").style.width=(r.width-36)+"px"}
const ORDER=["home","media","sys"];
function go(p){page=p;const at=ORDER.indexOf(p);$$(".tab").forEach(t=>t.classList.toggle("on",t.dataset.p===p));
 $$(".page").forEach(x=>{const i=ORDER.indexOf(x.id);x.classList.toggle("on",i===at);x.classList.toggle("before",i<at)});moveInk();restart()}
$$(".page").forEach(pg=>[...pg.children].forEach((c,i)=>c.style.setProperty("--i",i)));
$$(".tab").forEach(t=>t.onclick=()=>go(t.dataset.p));
/* clock + calendar */
function clock(){const d=new Date();$("#hh").textContent=String(d.getHours()).padStart(2,"0");$("#mm").textContent=String(d.getMinutes()).padStart(2,"0");
 $("#day").textContent=d.toLocaleDateString(undefined,{weekday:"long",day:"numeric",month:"long"})}
function calendar(){const d=new Date(),y=d.getFullYear(),m=d.getMonth();$("#calm").textContent=d.toLocaleDateString(undefined,{month:"long"});$("#caly").textContent=y;
 const first=(new Date(y,m,1).getDay()+6)%7,days=new Date(y,m+1,0).getDate(),prev=new Date(y,m,0).getDate(),cells=[];
 ["Mo","Tu","We","Th","Fr","Sa","Su"].forEach(w=>cells.push(`<div class="w">${w}</div>`));
 for(let i=0;i<42;i++){const n=i-first+1;let txt,cls="d";if(n<1){txt=prev+n;cls+=" x"}else if(n>days){txt=n-days;cls+=" x"}else{txt=n;if(n===d.getDate())cls+=" t"}cells.push(`<div class="${cls}">${txt}</div>`)}
 $("#calg").innerHTML=cells.join("")}
/* data */
async function info(){try{const i=await api.info();$("#hello").textContent="Hi, "+i.name.split(" ")[0];$("#os").textContent=i.os;$("#th").textContent="Espresso · "+i.theme;
 if(i.avatar){$("#av").style.backgroundImage=`url(${i.avatar})`;$("#av").textContent=""}else $("#av").textContent=(i.name||"?")[0].toUpperCase()}catch(e){}}
async function wx(){try{const w=await api.weather();if(!w)return;$("#wxt").textContent=w.temp+"°";$("#wxd").textContent=w.desc;$("#wxp").textContent=(w.place?w.place+" · ":"")+w.lo+"° / "+w.hi+"°";
 $("#wxi").innerHTML=WX[wxKind(w.desc)]}catch(e){}}
const up=s=>{const h=Math.floor(s/3600),m=Math.floor(s%3600/60),d=Math.floor(h/24);return "up "+(d?d+" day"+(d>1?"s ":" ")+(h%24)+" h":h?h+" h "+m+" min":m+" min")};
function spark(svg,data){if(!data.length)return;const n=60,w=300,h=80,pts=data.map((v,i)=>[(i+n-data.length)*w/(n-1),h-4-(v/100)*(h-8)]);
 const line=pts.map(p=>p.join(",")).join(" ");svg.innerHTML=`<defs><linearGradient id="g${svg.id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--accent)" stop-opacity=".45"/><stop offset="1" stop-color="var(--accent)" stop-opacity="0"/></linearGradient></defs>
 <polygon points="${pts[0][0]},${h} ${line} ${w},${h}" fill="url(#g${svg.id})"/><polyline points="${line}" fill="none" stroke="var(--accent)" stroke-width="2" vector-effect="non-scaling-stroke" stroke-linejoin="round"/>`}
async function stats(){try{const s=await api.stats();const d=s.disks[0]||{pct:0};
 $("#bcpu").style.height=s.cpu+"%";$("#tcpu").textContent=s.cpu+"%";$("#bram").style.height=s.ram+"%";$("#tram").textContent=s.ram+"%";$("#bdsk").style.height=d.pct+"%";$("#tdsk").textContent=d.pct+"%";
 $("#upt").textContent=up(s.uptime);
 if(page==="sys"){$("#gcpu").textContent=s.cpu+"%";$("#gram").textContent=s.ram+"%";$("#gramd").textContent=s.ram_used.toFixed(1)+" of "+s.ram_total.toFixed(0)+" GB in use";
  spark($("#scpu"),s.cpu_hist);spark($("#sram"),s.ram_hist);$("#up").textContent="Your PC has been "+up(s.uptime).replace("up ","on for ");
  $("#drvs").innerHTML=s.disks.map(x=>`<div class="drv"><b>${x.name}</b><small>${x.used.toFixed(0)} of ${x.total.toFixed(0)} GB</small><div class="tr"><i style="width:${x.pct}%"></i></div></div>`).join("")}}catch(e){}}
async function media(){try{const s=await api.state();st=s;t0=performance.now();document.body.classList.toggle("playing",!!(s.active&&s.playing));
 const t=s.active?(s.title||"Unknown"):"Nothing playing",a=s.active?(s.artist||" "):"Play something";$("#mt").textContent=$("#mt2").textContent=t;$("#ma").textContent=$("#ma2").textContent=a;
 $$(".ppi").forEach(p=>p.setAttribute("d",s.playing?PAUSE:PLAY));$("#dur").textContent=s.dur?fmt(s.dur):"0:00";
 $("#chip").innerHTML=s.active&&APP(s.app)?`<i></i>${APP(s.app)}`:"";
 if(s.key!==artKey){artKey=s.key;const u=s.active?await api.art():null,bg=u?`url("${u}")`:"none";$("#disc").style.backgroundImage=bg;$("#bigart").style.backgroundImage=bg;$("#disc").classList.toggle("noart",!u);$("#bigart").classList.toggle("noart",!u)}}catch(e){}}
let lv=new Array(48).fill(0),beat=0,ph=0;
async function level(){try{lv=await api.level()}catch(e){}}
function ring(){const c=$("#ring"),x=c.getContext("2d"),W=c.width,R=118,N=72,cs=getComputedStyle(document.documentElement);x.clearRect(0,0,W,W);
 const col=cs.getPropertyValue("--accent").trim()||"#C8A27A";x.strokeStyle=col;x.lineCap="round";x.lineWidth=7;ph+=0.035;
 const now=lv[lv.length-1]||0;beat+=((st.playing?now:0)-beat)*0.35;document.documentElement.style.setProperty("--beat",beat.toFixed(3));
 for(let i=0;i<N;i++){const a=i/N*Math.PI*2-Math.PI/2,k=Math.abs(((i/N)*2)%2-1),
  hist=lv[Math.floor((1-k)*(lv.length-1))]||0,wob=.55+.45*Math.sin(ph*3+i*1.7)*Math.sin(ph*1.3+i*.37);
  const len=st.playing?10+hist*96*wob+beat*20:9;          // canvas units (the canvas is drawn at 2x)
  x.globalAlpha=.35+.65*Math.min(1,len/70);const r0=214,c0=W/2;
  x.beginPath();x.moveTo(c0+Math.cos(a)*r0,c0+Math.sin(a)*r0);x.lineTo(c0+Math.cos(a)*(r0+len),c0+Math.sin(a)*(r0+len));x.stroke()}
 x.globalAlpha=1}
const APP=a=>{a=(a||"").toLowerCase();return /spotify/.test(a)?"Spotify":/chrome/.test(a)?"Chrome":/msedge|edge/.test(a)?"Edge":/firefox/.test(a)?"Firefox":
 /music|zune/.test(a)?"Media Player":/vlc/.test(a)?"VLC":a?a.split(/[\.!]/).filter(Boolean)[0]:""};
function seekDraw(){if(!shown)return;if(page==="media")ring();else{const now=lv[lv.length-1]||0;beat+=((st.playing?now:0)-beat)*0.35;document.documentElement.style.setProperty("--beat",beat.toFixed(3))}const p=pos(),f=st.dur?p/st.dur*100:0;$("#sbar .f").style.width=f+"%";$("#sbar .k").style.left=f+"%";$("#cur").textContent=fmt(p);requestAnimationFrame(seekDraw)}
async function lyrics(){try{const L=await api.lyrics();const inn=$("#lyrin");
 if(!L.lines.length){inn.innerHTML="";inn.style.transform="";$("#lyrnote").textContent=L.note||"";lyrKey=null;return}
 $("#lyrnote").textContent="";const key=L.lines.join("|");if(key!==lyrKey){lyrKey=key;inn.innerHTML=L.lines.map(x=>`<p>${x.replace(/</g,"&lt;")}</p>`).join("")}
 const ps=inn.children;[...ps].forEach((p,i)=>p.classList.toggle("cur",i===L.idx));const c=ps[Math.max(0,L.idx)];
 if(c){const box=$("#lyr").clientHeight;inn.style.transform=`translateY(${box/2-c.offsetTop-c.offsetHeight/2}px)`}}catch(e){}}
function restart(){stop();if(!shown)return;every(clock,1000);every(stats,1000);every(media,700);every(wx,4000);every(level,50);if(page==="media")every(lyrics,250)}
/* controls */
const pp=async()=>{st.playing=!st.playing;st.pos=pos();t0=performance.now();$$(".ppi").forEach(p=>p.setAttribute("d",st.playing?PAUSE:PLAY));document.body.classList.toggle("playing",st.playing);await api.toggle()};
$("#pp").onclick=$("#pp2").onclick=pp;$("#nx").onclick=$("#nx2").onclick=()=>api.next();$("#pv").onclick=$("#pv2").onclick=()=>api.prev();
$("#disc").onclick=$("#mt").onclick=$("#bigart").onclick=$("#chip").onclick=()=>api.open();
$$("#acts button").forEach(b=>{const label=b.lastChild.textContent;b.onclick=()=>{
 if(b.dataset.sure&&!b.classList.contains("sure")){b.classList.add("sure");b.lastChild.textContent=b.dataset.sure;
  setTimeout(()=>{b.classList.remove("sure");b.lastChild.textContent=label},3000);return}
 api.action(b.dataset.a)}});
const sb=$("#sbar");function at(e){const r=sb.getBoundingClientRect();return Math.max(0,Math.min(1,(e.clientX-r.left)/r.width))*(st.dur||0)}
sb.addEventListener("pointerdown",e=>{if(!st.can_seek)return;dragging=true;sb.classList.add("drag");sb.setPointerCapture(e.pointerId);dragPos=at(e)});
sb.addEventListener("pointermove",e=>{if(dragging)dragPos=at(e)});
sb.addEventListener("pointerup",async e=>{if(!dragging)return;dragPos=at(e);st.pos=dragPos;t0=performance.now();dragging=false;sb.classList.remove("drag");await api.seek(dragPos)});
/* open / close */
window.opening=(tab,attached)=>{api=api||(window.pywebview&&pywebview.api);if(!api)return;shown=true;clearTimeout(sleepT);document.body.classList.remove("asleep");
 document.body.classList.toggle("shell",!!attached);
 colors();calendar();clock();if(tab)go(tab);requestAnimationFrame(seekDraw);
 // fresh data once the panel has landed: during the motion it shows the last values, so nothing competes with it
 clearTimeout(window.wakeT);window.wakeT=setTimeout(()=>{if(shown){info();restart()}},attached?470:260);
 const r=$("#root");r.classList.add("out");document.body.classList.remove("open");
 requestAnimationFrame(()=>requestAnimationFrame(()=>{r.classList.remove("out");document.body.classList.add("open");moveInk()}))};
let sleepT=0;
window.closing=()=>{shown=false;stop();$("#root").classList.add("out");document.body.classList.remove("open");clearTimeout(sleepT);sleepT=setTimeout(()=>{if(!shown)document.body.classList.add("asleep")},400)};
window.addEventListener("keydown",e=>{if(e.key==="Escape")api&&api.hide();if(e.key==="Tab"){e.preventDefault();const o=["home","media","sys"];go(o[(o.indexOf(page)+(e.shiftKey?2:1))%3])}});
window.addEventListener("blur",()=>{if(shown&&api)api.hide()});
window.addEventListener("pywebviewready",()=>{api=pywebview.api;colors();moveInk();if(!shown)document.body.classList.add("asleep");
 // fill every card in the background before the first open, so it never opens on placeholders ("Hello", "--°")
 const pre=()=>{info();wx();stats();media()};setTimeout(pre,5000);setTimeout(()=>{wx();info()},30000)});
</script></body></html>"""
