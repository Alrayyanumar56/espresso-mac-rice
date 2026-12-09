"""Espresso Shell: the second desktop style (Studio > Bar & dock > Desktop style > Shell).

A soft frame runs around every screen with rounded inner corners, so the desktop and every window sit inside
it like a picture. A sidebar lives in the frame's left edge (the dashboard button, the app you're using,
quick settings, the clock and power), and panels such as the dashboard drop out of the frame itself: same
colour, curved joins where they meet it, so nothing floats or looks pasted on.

How it's drawn:
- The frame is a click-through layered window per monitor, painted once with PIL (anti-aliased corners, a
  soft inner shadow) and handed to Windows with per-pixel alpha. It costs one bitmap, not a browser.
- Windows' work area shrinks to the inside of the frame, so maximised windows fit it exactly.
- Panels that drop out of the frame are clipped by a window region while they slide; their rounded bottom
  corners and the curved joins are small layered windows of their own, which keeps every edge smooth.
Everything hides while a full-screen game or video is in front.
"""
import ctypes, ctypes.wintypes as W, json, os, sys, threading, time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

T_FRAME = 10          # frame thickness (logical px) on the top, right and bottom
BAR_W = 52            # sidebar width (logical px) on the main screen's left
RADIUS = 22           # inner corner radius
CFG = os.path.join(os.path.expanduser("~"), ".config", "espresso", "bar.json")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32")
kernel32 = ctypes.WinDLL("kernel32")
kernel32.GetCurrentThread.restype = W.HANDLE
kernel32.SetThreadPriority.argtypes = [W.HANDLE, ctypes.c_int]
kernel32.GetThreadPriority.argtypes = [W.HANDLE]
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
user32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]; user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
user32.CreateWindowExW.restype = W.HWND
user32.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
user32.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
user32.UpdateLayeredWindow.argtypes = [W.HWND, W.HDC, ctypes.c_void_p, ctypes.c_void_p, W.HDC, ctypes.c_void_p, W.DWORD, ctypes.c_void_p, W.DWORD]
user32.GetDC.restype = W.HDC; user32.GetDC.argtypes = [W.HWND]
user32.ReleaseDC.argtypes = [W.HWND, W.HDC]
user32.SetWindowRgn.argtypes = [W.HWND, W.HANDLE, W.BOOL]
user32.MonitorFromPoint.restype = W.HANDLE
user32.GetMonitorInfoW.argtypes = [W.HANDLE, ctypes.c_void_p]
user32.SystemParametersInfoW.argtypes = [W.UINT, W.UINT, ctypes.c_void_p, W.UINT]
user32.GetForegroundWindow.restype = W.HWND
user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
user32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.FindWindowW.restype = W.HWND
user32.SetWindowLongW.argtypes = [W.HWND, ctypes.c_int, W.LONG]
user32.GetWindowLongW.argtypes = [W.HWND, ctypes.c_int]
gdi32.CreateCompatibleDC.restype = W.HDC; gdi32.CreateCompatibleDC.argtypes = [W.HDC]
gdi32.CreateDIBSection.restype = W.HBITMAP
gdi32.CreateDIBSection.argtypes = [W.HDC, ctypes.c_void_p, W.UINT, ctypes.POINTER(ctypes.c_void_p), W.HANDLE, W.DWORD]
gdi32.SelectObject.argtypes = [W.HDC, W.HGDIOBJ]; gdi32.SelectObject.restype = W.HGDIOBJ
gdi32.DeleteObject.argtypes = [W.HGDIOBJ]; gdi32.DeleteDC.argtypes = [W.HDC]
gdi32.CreateRectRgn.restype = W.HANDLE
gdi32.CombineRgn.argtypes = [W.HANDLE, W.HANDLE, W.HANDLE, ctypes.c_int]

def enabled():
    try:
        return json.load(open(CFG, encoding="utf-8")).get("style") == "shell"
    except Exception:
        return False

# ----------------------------------------------------------------- colours
def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))

def _rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def tone():
    """light (paper, like a sunny desk) | dark (deep roast) | auto (follows how bright the wallpaper is)."""
    try:
        t = json.load(open(CFG, encoding="utf-8")).get("shelltone", "light")
    except Exception:
        t = "light"
    if t == "auto":
        try:
            t = "light" if sys.modules["theme"].wall_is_bright() else "dark"
        except Exception:
            t = "light"
    return "dark" if t == "dark" else "light"

def palette():
    """The shell's soft palette, from the current theme. Light: a warm paper colour for the frame and panels,
    the theme's darkest shade for text, its middle shades for accents. Dark: the theme's deep roast tones with
    cream text."""
    th = sys.modules.get("theme")
    try:
        key = th.read(th.STATE).strip() if os.path.exists(th.STATE) else "espresso"
        T = th.Tint(th.THEMES.get(key, th.THEMES["espresso"]))
        g = lambda h: _rgb(T.hex6(h))
    except Exception:
        g = _rgb
    hi, cream, ink, warm, muted, mid = g("F6EDE2"), g("EADBC8"), g("1A120E"), g("7A5238"), g("A47B55"), g("4E3424")
    if tone() == "dark":
        paper = _mix(g("1A120E"), g("2A1C15"), 0.55)
        soft, accent = g("E6CBA8"), g("C8A27A")
        return {"paper": paper, "card": _mix(paper, hi, 0.06), "card2": _mix(paper, hi, 0.1), "ink": hi,
                "dim": _mix(hi, paper, 0.42), "accent": accent, "accent2": muted, "mid": _mix(paper, hi, 0.12), "hi": hi,
                "cream": cream, "dark": True}
    paper = _mix(hi, (255, 255, 255), 0.22)              # light, with a clear hint of the theme (like warm paper)
    return {"paper": paper, "card": _mix(paper, cream, 0.55), "card2": _mix(paper, cream, 0.9), "ink": ink,
            "dim": _mix(ink, paper, 0.42), "accent": warm, "accent2": muted, "mid": mid, "hi": hi, "cream": cream, "dark": False}

def hexc(c):
    return "#%02X%02X%02X" % c

# ----------------------------------------------------------------- monitors and scale
class MonInfo(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD)]

def monitors():
    """[(rect, work, primary, scale)] for every screen, in physical pixels."""
    out = []
    MONENUMPROC = ctypes.WINFUNCTYPE(W.BOOL, W.HANDLE, W.HDC, ctypes.POINTER(W.RECT), W.LPARAM)
    def cb(h, _dc, _r, _):
        mi = MonInfo(); mi.cbSize = ctypes.sizeof(MonInfo); user32.GetMonitorInfoW(h, ctypes.byref(mi))
        dx, dy = ctypes.c_uint(), ctypes.c_uint()
        try:
            ctypes.windll.shcore.GetDpiForMonitor(h, 0, ctypes.byref(dx), ctypes.byref(dy)); s = dx.value / 96
        except Exception:
            s = 1.0
        r, w = mi.rcMonitor, mi.rcWork
        out.append(((r.left, r.top, r.right, r.bottom), (w.left, w.top, w.right, w.bottom), bool(mi.dwFlags & 1), s))
        return True
    user32.EnumDisplayMonitors(None, None, MONENUMPROC(cb), 0)
    return out

def inner(mon):
    """The inside of the frame (where windows live) for one monitor."""
    (l, t, r, b), _, primary, s = mon
    left = round((BAR_W if primary else T_FRAME) * s)
    th = round(T_FRAME * s)
    return (l + left, t + th, r - th, b - th)

# ----------------------------------------------------------------- layered windows (per-pixel alpha)
_cls_done = [False]
_keep = []

def _wndproc(h, msg, wp, lp):
    if msg == 0x0084:            # WM_NCHITTEST: let clicks through
        return -1
    return user32.DefWindowProcW(h, msg, wp, lp)
_WNDPROC = WNDPROC(_wndproc)

class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", W.HINSTANCE), ("hIcon", W.HICON), ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH),
                ("lpszMenuName", W.LPCWSTR), ("lpszClassName", W.LPCWSTR)]

def layered_window(title):
    if not _cls_done[0]:
        wc = WNDCLASSW(); wc.lpfnWndProc = _WNDPROC; wc.hInstance = kernel32.GetModuleHandleW(None); wc.lpszClassName = "EspressoShellLayer"
        user32.RegisterClassW(ctypes.byref(wc)); _cls_done[0] = True
    ex = 0x00080000 | 0x00000020 | 0x00000080 | 0x00000008 | 0x08000000   # LAYERED TRANSPARENT TOOLWINDOW TOPMOST NOACTIVATE
    return user32.CreateWindowExW(ex, "EspressoShellLayer", title, 0x80000000, 0, 0, 1, 1, None, None,
                                  kernel32.GetModuleHandleW(None), None)

class BLEND(ctypes.Structure):
    _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_ubyte)]

class BIH(ctypes.Structure):
    _fields_ = [("size", W.DWORD), ("w", W.LONG), ("h", W.LONG), ("planes", W.WORD), ("bits", W.WORD), ("comp", W.DWORD),
                ("img", W.DWORD), ("xpm", W.LONG), ("ypm", W.LONG), ("used", W.DWORD), ("imp", W.DWORD)]

def paint(hwnd, img, x, y, alpha=255):
    """Put an RGBA PIL image on a layered window at x, y (physical px)."""
    w, h = img.size
    a = np.asarray(img, np.uint16)
    pm = (a[..., :3] * a[..., 3:4] // 255).astype(np.uint8)
    bgra = np.dstack([pm[..., 2], pm[..., 1], pm[..., 0], a[..., 3].astype(np.uint8)]).tobytes()
    screen = user32.GetDC(None); mdc = gdi32.CreateCompatibleDC(screen)
    bi = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0); bits = ctypes.c_void_p()
    bmp = gdi32.CreateDIBSection(mdc, ctypes.byref(bi), 0, ctypes.byref(bits), None, 0)
    ctypes.memmove(bits, bgra, len(bgra)); old = gdi32.SelectObject(mdc, bmp)
    pt, size, src = W.POINT(x, y), W.SIZE(w, h), W.POINT(0, 0)
    user32.UpdateLayeredWindow(hwnd, screen, ctypes.byref(pt), ctypes.byref(size), mdc, ctypes.byref(src), 0,
                               ctypes.byref(BLEND(0, 0, alpha, 1)), 2)
    gdi32.SelectObject(mdc, old); gdi32.DeleteObject(bmp); gdi32.DeleteDC(mdc); user32.ReleaseDC(None, screen)

def aa_disc(r, colour, quadrant):
    """An anti-aliased quarter disc of radius r: quadrant 'tl', 'tr', 'bl' or 'br' says where the round part
    points. Drawn 4x and scaled down."""
    k = 4
    big = Image.new("L", (r * 2 * k, r * 2 * k), 0)
    ImageDraw.Draw(big).ellipse((0, 0, r * 2 * k - 1, r * 2 * k - 1), fill=255)
    m = big.resize((r * 2, r * 2), Image.LANCZOS)
    box = {"tl": (0, 0, r, r), "tr": (r, 0, 2 * r, r), "bl": (0, r, r, 2 * r), "br": (r, r, 2 * r, 2 * r)}[quadrant]
    m = m.crop(box)
    img = Image.new("RGBA", (r, r), colour + (0,)); img.putalpha(m)
    return img

def fillet(r, colour, quadrant):
    """The inverse of aa_disc: colour everywhere except a quarter disc (a concave corner)."""
    d = aa_disc(r, colour, quadrant)
    a = Image.eval(d.getchannel("A"), lambda v: 255 - v)
    img = Image.new("RGBA", (r, r), colour + (0,)); img.putalpha(a)
    return img

# ----------------------------------------------------------------- the frame
def frame_image(mon, pal):
    (l, t, r, b), _, primary, s = mon
    W_, H_ = r - l, b - t
    il, it, ir, ib = (x - o for x, o in zip(inner(mon), (l, t, l, t)))
    rad = round(RADIUS * s)
    col = pal["paper"]
    k = 4                                                   # the hole, drawn 4x around the corners for smooth edges
    alpha = Image.new("L", (W_, H_), 255)
    d = ImageDraw.Draw(alpha)
    d.rectangle((il, it + rad, ir - 1, ib - rad - 1), fill=0)
    d.rectangle((il + rad, it, ir - rad - 1, ib - 1), fill=0)
    big = Image.new("L", (rad * 2 * k, rad * 2 * k), 255)
    ImageDraw.Draw(big).ellipse((0, 0, rad * 2 * k - 1, rad * 2 * k - 1), fill=0)
    corner = big.resize((rad * 2, rad * 2), Image.LANCZOS)
    for (cx, cy, box) in ((il, it, (0, 0, rad, rad)), (ir - rad, it, (rad, 0, 2 * rad, rad)),
                          (il, ib - rad, (0, rad, rad, 2 * rad)), (ir - rad, ib - rad, (rad, rad, 2 * rad, 2 * rad))):
        alpha.paste(corner.crop(box), (cx, cy))
    # a soft shadow cast inwards by the frame, so it reads as a raised rim and not a flat sticker
    sh = alpha.resize((W_ // 4, H_ // 4)).filter(ImageFilter.GaussianBlur(3)).resize((W_, H_), Image.BILINEAR)
    sh = Image.eval(sh, lambda v: v * 46 // 255)
    out = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    out.putalpha(sh)
    body = Image.new("RGBA", (W_, H_), col + (255,)); body.putalpha(alpha)
    out.alpha_composite(body)
    return out

# ----------------------------------------------------------------- reserved space (app bars, like the taskbar)
class APPBARDATA(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("hWnd", W.HWND), ("uCallbackMessage", W.UINT), ("uEdge", W.UINT), ("rc", W.RECT), ("lParam", W.LPARAM)]

shell32 = ctypes.WinDLL("shell32")
shell32.SHAppBarMessage.argtypes = [W.DWORD, ctypes.POINTER(APPBARDATA)]
shell32.SHAppBarMessage.restype = ctypes.c_size_t

def appbar(hwnd, edge, rect, new=True):
    """Ask Windows to keep `rect` (a strip along one edge of a screen) free of maximised windows."""
    d = APPBARDATA(ctypes.sizeof(APPBARDATA), hwnd, 0x8000 + 77, edge, W.RECT(*rect), 0)
    if new:
        shell32.SHAppBarMessage(0, ctypes.byref(d))           # ABM_NEW
    shell32.SHAppBarMessage(2, ctypes.byref(d))               # ABM_QUERYPOS
    d.rc = W.RECT(*rect)
    shell32.SHAppBarMessage(3, ctypes.byref(d))               # ABM_SETPOS

def appbar_remove(hwnd):
    d = APPBARDATA(ctypes.sizeof(APPBARDATA), hwnd, 0, 0, W.RECT(), 0)
    shell32.SHAppBarMessage(1, ctypes.byref(d))               # ABM_REMOVE

def edges(mon):
    """The four strips the frame takes on one screen: [(edge, rect)]."""
    (l, t, r, b), _, primary, s = mon
    il, it, ir, ib = inner(mon)
    return [(0, (l, t, il, b)), (1, (l, t, r, it)), (2, (ir, t, r, b)), (3, (l, ib, r, b))]

class Shell:
    """The frame, the reserved space and the sidebar. Started by the media helper; shows itself while Studio's
    Desktop style is Shell and hides during full-screen games."""
    def __init__(self, busy):
        self.busy, self.on, self.frames, self.pal, self.sig = busy, False, {}, None, None
        self.bars = {}                 # (monitor index, edge) -> app bar window
        self.fading = False
        self.sidebar = None            # set by the media helper (a pywebview window)
        self.ready = threading.Event()
        self.q = []
        threading.Thread(target=self._ui, daemon=True).start()
        self.ready.wait(5)
        threading.Thread(target=self._watch, daemon=True).start()

    # all layered windows live on one thread with a message loop
    def _ui(self):
        try:
            user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass
        self.tid = kernel32.GetCurrentThreadId()
        self.ready.set()
        msg = W.MSG()
        while True:
            while self.q:
                fn = self.q.pop(0)
                try:
                    fn()
                except Exception:
                    pass
            if user32.MsgWaitForMultipleObjects(0, None, False, 50, 0x04FF) == 0:
                while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    user32.TranslateMessage(ctypes.byref(msg)); user32.DispatchMessageW(ctypes.byref(msg))

    def call(self, fn):
        done = threading.Event()
        def run():
            try:
                fn()
            finally:
                done.set()
        self.q.append(run); done.wait(5)

    def _watch(self):
        hidden_for_game = False
        time.sleep(4)                      # let the browser windows start first
        while True:
            try:
                want = enabled()
                if want and not self.on:
                    self.start()
                elif not want and self.on:
                    self.stop()
                if self.on:
                    game = self.busy()
                    if game != hidden_for_game:
                        hidden_for_game = game
                        if game:                                     # out of the way at once
                            for h in self.frames.values():
                                user32.ShowWindow(h, 0)
                            if self.sidebar:
                                self.sidebar.hide()
                        else:                                        # back with the soft entrance
                            for h in self.frames.values():
                                user32.UpdateLayeredWindow(h, None, None, None, None, None, 0, ctypes.byref(BLEND(0, 0, 0, 1)), 2)
                                user32.ShowWindow(h, 8)
                            self.appear(True)
                    if not game and time.time() - getattr(self, "_refreshed", 0) > 2:
                        self._refreshed = time.time()
                        self.refresh()
            except Exception:
                pass
            time.sleep(0.4)                # full screen in front: out of the way within half a second

    def signature(self):
        try:
            th = sys.modules["theme"]; key = th.read(th.STATE).strip()
        except Exception:
            key = ""
        return (key, tone(), tuple(m[0] for m in monitors()))

    def refresh(self):
        """Repaint when the theme or the screens change; keep the work area inside the frame."""
        sig = self.signature()
        if sig != self.sig:
            self.sig, self.pal = sig, palette()
            self.call(self._paint_all)
            self.place_sidebar()
        mons = monitors()
        if any(m[1] != inner(m) for m in mons):     # someone (Explorer, Seelen) took the space back: reserve it again
            again = time.time() - getattr(self, "_redo", 0) > 60     # after an Explorer restart the old app bars are gone
            if again:
                self._redo = time.time()
            self.call(lambda: self._reserve(mons, again))

    def _reserve(self, mons, again=False):
        for i, m in enumerate(mons):
            for edge, rect in edges(m):
                h = self.bars.get((i, edge))
                fresh = h is None
                if fresh:
                    h = self.bars[(i, edge)] = layered_window(f"Espresso Frame Edge {i}.{edge}")
                elif again:                  # register from scratch (Explorer forgets app bars when it restarts)
                    appbar_remove(h)
                appbar(h, edge, rect, new=fresh or again)

    def _paint_all(self):
        mons = monitors()
        for i, m in enumerate(mons):
            h = self.frames.get(i)
            if not h:
                h = self.frames[i] = layered_window(f"Espresso Frame {i}")
            img = frame_image(m, self.pal)
            paint(h, img, m[0][0], m[0][1], alpha=0 if self.fading else 255)
            user32.SetWindowPos(h, W.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0040)   # topmost, show, no move
        for i in list(self.frames):
            if i >= len(mons):
                user32.DestroyWindow(self.frames.pop(i))

    def place_sidebar(self):
        sb = self.sidebar
        if not sb:
            return
        m = next((m for m in monitors() if m[2]), None)
        if not m:
            return
        (l, t, r, b), _, _, s = m
        h = user32.FindWindowW(None, SIDEBAR_TITLE)
        if h:
            user32.SetWindowPos(h, W.HWND(-1), l, t, round(BAR_W * s), b - t, 0x0010 | 0x0040)
        try:
            sb.evaluate_js("window.colors && colors()")
        except Exception:
            pass

    def appear(self, show, dur=None):
        """Fade the frames and slide the sidebar in from (or out to) the left edge, one step per screen refresh."""
        dur = dur or (0.5 if show else 0.3)
        sb = user32.FindWindowW(None, SIDEBAR_TITLE) if self.sidebar else None
        m = next((m for m in monitors() if m[2]), None)
        if sb and m:
            (l, t, r, b), _, _, s = m
            w = round(BAR_W * s)
            if show:
                user32.SetWindowPos(sb, W.HWND(-1), l - w, t, w, b - t, 0x0010)
                self.sidebar.show()
        ease = EMPHASIZED_IN if show else EMPHASIZED_OUT
        start = time.perf_counter()
        while True:
            k = min(1.0, (time.perf_counter() - start) / dur)
            e = ease(k) if show else 1 - ease(k)
            for h in list(self.frames.values()):
                user32.UpdateLayeredWindow(h, None, None, None, None, None, 0, ctypes.byref(BLEND(0, 0, round(255 * e), 1)), 2)
            if sb and m:
                user32.SetWindowPos(sb, None, l - w + round(w * e), t, 0, 0, 0x0001 | 0x0004 | 0x0010)
            if k >= 1:
                break
            dwm.DwmFlush()
        if sb and not show:
            self.sidebar.hide()

    def start(self):
        self.on, self.sig, self.fading = True, None, True
        self.refresh()
        if self.sidebar:
            h = user32.FindWindowW(None, SIDEBAR_TITLE)
            if h:   # no taskbar button, no Alt+Tab
                user32.SetWindowLongW(h, -20, (user32.GetWindowLongW(h, -20) | 0x80 | 0x08000000) & ~0x40000)
        self.appear(True)
        self.fading = False
        self.place_sidebar()

    def stop(self):
        self.on = False
        try:
            self.appear(False)
        except Exception:
            pass
        for h in list(self.frames.values()):
            self.call(lambda h=h: user32.DestroyWindow(h))
        self.frames = {}
        if self.sidebar:
            self.sidebar.hide()
        def release():                     # give the space back (Seelen / the taskbar take theirs again)
            for h in self.bars.values():
                appbar_remove(h); user32.DestroyWindow(h)
            self.bars.clear()
        self.call(release)

# ----------------------------------------------------------------- panels that drop out of the frame
class Drop:
    """Makes a frameless window look like it grows out of the frame's top edge: a window region clips it
    while it slides, two small layered windows round its bottom corners and two more curve the joins."""
    def __init__(self, shell, hwnd):
        self.sh, self.hwnd, self.pieces = shell, hwnd, []

    def _pieces(self, pal, r):
        if len(self.pieces) == 4:
            return
        def mk():
            for n in ("bl", "br", "jl", "jr"):
                self.pieces.append(layered_window(f"Espresso Join {n}"))
        self.sh.call(mk)

    def rects(self, mon, w, h):
        l, t, rr, b = inner(mon)             # centred in the frame's inside, flush with its top edge
        return l + (rr - l - w) // 2, t

    def region(self, w, h, vis, r):
        """Visible part: the top `vis` pixels, minus square notches at its bottom corners (layered pieces draw
        the round corners there, anti-aliased against whatever is behind)."""
        rg = gdi32.CreateRectRgn(0, 0, w, max(1, vis))
        if vis > r:
            for x0 in (0, w - r):
                n = gdi32.CreateRectRgn(x0, vis - r, x0 + r, vis)
                gdi32.CombineRgn(rg, rg, n, 4)                      # RGN_DIFF
                gdi32.DeleteObject(n)
        return rg

    def prepare(self, mon, w, h):
        """Before the window is shown: put it in place with nothing visible, so no frame flashes at full size."""
        x, y = self.rects(mon, w, h)
        user32.SetWindowRgn(self.hwnd, gdi32.CreateRectRgn(0, 0, w, 1), False)
        user32.SetWindowPos(self.hwnd, W.HWND(-1), x, y, w, h, 0x0010)

    def run(self, opening, mon, w, h, dur=None):
        """Grow (or shrink) the panel out of the frame. Each step waits for the screen's next refresh (DwmFlush),
        so it moves exactly once per frame: no doubled or skipped frames, which is what reads as stutter."""
        dur = dur or (0.46 if opening else 0.28)
        (ml, mt, mr, mb), _, _, s = mon
        pal = self.sh.pal or palette()
        r = round(RADIUS * s)
        self._pieces(pal, r)
        x, y = self.rects(mon, w, h)
        col = pal["paper"]
        key = (r, col)
        if getattr(self, "_drawn", None) != key:           # draw the four pieces once; after that they only move
            self._drawn = key
            bl_h, br_h, jl_h, jr_h = self.pieces
            paint(bl_h, aa_disc(r, col, "bl"), x, y); paint(br_h, aa_disc(r, col, "br"), x + w - r, y)
            # concave joins either side, under the frame: paper with a quarter-circle bitten out of the far corner
            paint(jl_h, fillet(r, col, "tr"), x - r, y); paint(jr_h, fillet(r, col, "tl"), x + w, y)
        bl_h, br_h, jl_h, jr_h = self.pieces
        MOVE, NOSZ = 0x0010 | 0x0004, 0x0001                  # NOACTIVATE|NOZORDER, NOSIZE
        user32.SetWindowPos(jl_h, None, x - r, y, 0, 0, MOVE | NOSZ)
        user32.SetWindowPos(jr_h, None, x + w, y, 0, 0, MOVE | NOSZ)
        for hh in self.pieces:                                # above the panel, once
            user32.SetWindowPos(hh, W.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
        ease = EMPHASIZED_IN if opening else EMPHASIZED_OUT
        corners = None
        def place(vis):
            nonlocal corners
            user32.SetWindowRgn(self.hwnd, self.region(w, h, vis, r), True)
            show = vis > r
            if show:
                user32.SetWindowPos(bl_h, None, x, y + vis - r, 0, 0, MOVE | NOSZ)
                user32.SetWindowPos(br_h, None, x + w - r, y + vis - r, 0, 0, MOVE | NOSZ)
            if show != corners:
                corners = show
                for hh in (bl_h, br_h):
                    user32.ShowWindow(hh, 8 if show else 0)
        if opening:
            for hh in (jl_h, jr_h):
                user32.ShowWindow(hh, 8)
        # for the length of the motion: this thread first in line, and Python hands it the lock sooner, so no
        # other helper thread (lyrics, the dock watcher...) can make it miss a screen refresh
        old_switch = sys.getswitchinterval(); sys.setswitchinterval(0.0005)
        thread = kernel32.GetCurrentThread(); old_prio = kernel32.GetThreadPriority(thread)
        kernel32.SetThreadPriority(thread, 2)                 # THREAD_PRIORITY_HIGHEST
        start = time.perf_counter()
        steps = []
        while True:
            k = min(1.0, (time.perf_counter() - start) / dur)
            e = ease(k) if opening else 1 - ease(k)
            place(max(1, round(h * e)))
            steps.append((round((time.perf_counter() - start) * 1000), max(1, round(h * e))))
            if k >= 1:
                break
            dwm.DwmFlush()                                    # wait for the next screen refresh
        kernel32.SetThreadPriority(thread, old_prio); sys.setswitchinterval(old_switch)
        self.last = steps                                     # (ms, visible px) per step, for checking smoothness
        if os.environ.get("ESP_TRACE"):
            with open(os.path.join(os.environ["TEMP"], "drop-trace.txt"), "a") as f:
                f.write(repr((opening, bool(user32.IsWindowVisible(self.hwnd)), steps)) + "\n")
        if not opening:
            for hh in self.pieces:
                user32.ShowWindow(hh, 0)
        return x, y

def bezier(x1, y1, x2, y2):
    """A CSS-style cubic-bezier easing function."""
    def at(t, a, b):
        return 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + t ** 3
    def f(x):
        if x <= 0 or x >= 1:
            return min(1.0, max(0.0, x))
        lo, hi = 0.0, 1.0
        for _ in range(28):                                   # solve x(t) = x
            t = (lo + hi) / 2
            if at(t, x1, x2) < x:
                lo = t
            else:
                hi = t
        return at((lo + hi) / 2, y1, y2)
    return f

EMPHASIZED_IN = bezier(0.2, 0.0, 0.0, 1.0)      # Material 3 "emphasized": a gentle start and a long, soft landing
EMPHASIZED_OUT = bezier(0.3, 0.0, 0.8, 0.15)    # "emphasized accelerate": gentle start, quick exit
dwm = ctypes.WinDLL("dwmapi")

# ----------------------------------------------------------------- the sidebar page
SIDEBAR_TITLE = "Espresso Sidebar"

NAMES = {"chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "code": "VS Code", "explorer": "File Explorer",
         "spotify": "Spotify", "discord": "Discord", "claude": "Claude", "windowsterminal": "Terminal", "devenv": "Visual Studio",
         "steam": "Steam", "steamwebhelper": "Steam", "whatsapp": "WhatsApp", "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint",
         "espresso": "Espresso", "obs64": "OBS", "vlc": "VLC", "notepad": "Notepad", "taskmgr": "Task Manager", "applicationframehost": ""}

def app_name(hwnd):
    pid = W.DWORD(); user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return ""
    buf = ctypes.create_unicode_buffer(520); n = W.DWORD(520)
    kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)); kernel32.CloseHandle(h)
    exe = os.path.splitext(os.path.basename(buf.value))[0]
    return NAMES.get(exe.lower(), exe[:1].upper() + exe[1:])

# ----------------------------------------------------------------- open apps (the sidebar's app icons)
_icons = {}

def exe_path(hwnd):
    pid = W.DWORD(); user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return ""
    buf = ctypes.create_unicode_buffer(520); n = W.DWORD(520)
    kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)); kernel32.CloseHandle(h)
    return buf.value

def icon_url(path, size=48):
    """An app's icon as a PNG data URL (cached per exe)."""
    if path in _icons:
        return _icons[path]
    url = ""
    try:
        import base64, io
        hicon = W.HICON(); iid = W.UINT()
        if user32.PrivateExtractIconsW(path, 0, size, size, ctypes.byref(hicon), ctypes.byref(iid), 1, 0) and hicon:
            screen = user32.GetDC(None); dc = gdi32.CreateCompatibleDC(screen)
            bi = BIH(ctypes.sizeof(BIH), size, -size, 1, 32, 0, 0, 0, 0, 0, 0); bits = ctypes.c_void_p()
            bmp = gdi32.CreateDIBSection(dc, ctypes.byref(bi), 0, ctypes.byref(bits), None, 0); old = gdi32.SelectObject(dc, bmp)
            user32.DrawIconEx(dc, 0, 0, hicon, size, size, 0, None, 3)
            raw = ctypes.string_at(bits, size * size * 4)
            gdi32.SelectObject(dc, old); gdi32.DeleteObject(bmp); gdi32.DeleteDC(dc); user32.ReleaseDC(None, screen); user32.DestroyIcon(hicon)
            im = Image.frombuffer("RGBA", (size, size), raw, "raw", "BGRA", 0, 1)
            if im.getchannel("A").getextrema()[1] == 0:          # an old icon without alpha: treat black as see-through
                im.putalpha(255)
            b = io.BytesIO(); im.save(b, "PNG"); url = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    except Exception:
        url = ""
    _icons[path] = url
    return url

SKIP = ("espresso.exe", "textinputhost.exe", "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe",
        "lockapp.exe", "seelen-ui.exe", "rainmeter.exe", "flow.launcher.exe", "systemsettings.exe")

def open_apps(limit=9):
    """The apps with a normal window open, once each, oldest first: [(exe path, hwnd)]."""
    out, seen = [], set()
    cloaked = ctypes.c_int()
    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def cb(h, _):
        if not user32.IsWindowVisible(h) or user32.GetWindow(h, 4):          # visible, no owner
            return True
        ex = user32.GetWindowLongW(h, -20)
        if ex & 0x80 and not ex & 0x40000:                                   # tool windows (unless APPWINDOW)
            return True
        if user32.GetWindowTextLengthW(h) == 0:
            return True
        ctypes.windll.dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), 4)
        if cloaked.value:                                                    # hidden UWP / other desktop
            return True
        p = exe_path(h)
        base = os.path.basename(p).lower()
        if not p or base in SKIP or p in seen:
            return True
        seen.add(p); out.append((p, h))
        return True
    user32.EnumWindows(cb, 0)
    return out[:limit]

user32.GetWindow.restype = W.HWND
user32.GetWindow.argtypes = [W.HWND, W.UINT]
user32.DrawIconEx.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int, W.HICON, ctypes.c_int, ctypes.c_int, W.UINT, W.HBRUSH, W.UINT]
user32.PrivateExtractIconsW.argtypes = [W.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(W.HICON), ctypes.POINTER(W.UINT), W.UINT, W.UINT]
user32.DestroyIcon.argtypes = [W.HICON]
user32.IsIconic.argtypes = [W.HWND]
user32.SetForegroundWindow.argtypes = [W.HWND]
user32.IsWindowVisible.argtypes = [W.HWND]
user32.GetWindowTextLengthW.argtypes = [W.HWND]

def keys(*vks):
    for v in vks:
        user32.keybd_event(v, 0, 0, 0)
    for v in reversed(vks):
        user32.keybd_event(v, 0, 2, 0)

def bring(hwnd):
    """Bring a window to the front (restoring it when minimised). A tap of Alt lets us take the foreground."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    user32.keybd_event(0x12, 0, 0, 0); user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)

class SidebarApi:
    def __init__(self, shell, dash, media, side=None):
        self._s, self._d, self._m, self._side = shell, dash, media, side
    def colors(self):
        p = self._s.pal or palette()
        return {k: hexc(v) for k, v in p.items() if isinstance(v, tuple)}
    def dashboard(self, tab=""):
        if self._d:
            fn = self._d.open_tab if tab else self._d.toggle
            threading.Thread(target=fn, args=(tab,) if tab else (), daemon=True).start()
    def status(self):
        h = user32.GetForegroundWindow()
        t = ctypes.create_unicode_buffer(256); user32.GetWindowTextW(h, t, 256)
        title = t.value
        try:
            name = app_name(h)
        except Exception:
            name = ""
        c = ctypes.create_unicode_buffer(64); user32.GetClassNameW(h, c, 64)
        if c.value in ("Progman", "WorkerW", "Shell_TrayWnd") or title.startswith("Espresso "):
            name, title = "Desktop", "Desktop"
        st = self._m.now() if self._m else {}
        return {"title": title or "Desktop", "app": name, "playing": bool(st.get("playing")), "music": st.get("title", "") if st.get("active") else ""}
    def apps(self):
        fg = exe_path(user32.GetForegroundWindow())
        return [{"id": p, "hwnd": int(h), "icon": icon_url(p), "name": NAMES.get(os.path.splitext(os.path.basename(p))[0].lower(),
                 os.path.splitext(os.path.basename(p))[0]), "active": p == fg} for p, h in open_apps()]
    def focus(self, hwnd):
        try:
            bring(W.HWND(int(hwnd)))
        except Exception:
            pass
    # the status icons: each one does its thing in one click
    def system(self):
        import sysctl
        v = sysctl.volume()
        return {"net": sysctl.network(), "bt": sysctl.bluetooth(), "night": sysctl.night_light(),
                "vol": v["level"], "muted": v["muted"], "ws": sysctl.workspaces()}
    def bluetooth(self, on):
        import sysctl
        threading.Thread(target=sysctl.set_bluetooth, args=(bool(on),), daemon=True).start()
    def night(self, on):
        import sysctl
        sysctl.set_night_light(bool(on))
    def volume(self, step):
        import sysctl
        v = sysctl.volume()
        if step == "mute":
            sysctl.set_volume(muted=not v["muted"])
        else:
            sysctl.set_volume(max(0, min(100, v["level"] + int(step))))
    def network(self):
        os.startfile("ms-settings:network")
    def workspace(self, i):
        import sysctl
        threading.Thread(target=sysctl.go_workspace, args=(i,), daemon=True).start()
    def new_workspace(self):
        import sysctl
        sysctl.new_workspace()
    def side(self, view):
        if self._side:
            self._side.toggle(view)

def sidebar_html():
    return SIDEBAR_HTML

SIDEBAR_HTML = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
:root{--paper:#FBF6F0;--card:#F1E6DA;--card2:#E9DACA;--ink:#1A120E;--dim:#8A7A70;--accent:#7A5238;--accent2:#A47B55;
 --emph:cubic-bezier(.2,0,0,1);--tone:color-mix(in srgb,var(--accent) 14%,var(--paper));--tone2:color-mix(in srgb,var(--accent) 24%,var(--paper))}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;overflow:hidden;background:var(--paper);color:var(--ink);font-family:"Segoe UI Variable Text","Segoe UI",sans-serif;user-select:none;-webkit-user-select:none}
#bar{height:100%;display:flex;flex-direction:column;align-items:center;padding:10px 0 12px}
button{all:unset;display:grid;place-items:center;width:36px;height:36px;border-radius:12px;cursor:pointer;color:var(--ink);position:relative;
 transition:background .25s var(--emph),border-radius .3s var(--emph),transform .15s var(--emph),color .2s}
button:hover{background:var(--tone)}button:active{transform:scale(.88)}
button svg{width:19px;height:19px;stroke:currentColor;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
#logo{width:38px;height:38px;border-radius:14px;background:var(--accent);color:var(--paper);margin-bottom:10px}
#logo:hover{border-radius:19px;background:var(--accent2)}
/* workspaces: a pill per desktop, the current one long (like caelestia) */
#ws{display:flex;flex-direction:column;align-items:center;gap:5px;padding:7px 0;border-radius:18px;background:var(--tone);width:38px}
#ws i{display:block;width:10px;height:10px;border-radius:5px;background:color-mix(in srgb,var(--ink) 30%,transparent);cursor:pointer;
 transition:height .35s var(--emph),background .25s}
#ws i:hover{background:color-mix(in srgb,var(--ink) 55%,transparent)}
#ws i.on{height:26px;background:var(--accent)}
#ws b{display:grid;place-items:center;width:20px;height:0;overflow:hidden;font:700 14px "Segoe UI Variable Display";color:var(--dim);cursor:pointer;
 opacity:0;margin-top:-5px;transition:opacity .2s,height .3s var(--emph),margin .3s var(--emph)}
#ws:hover b{opacity:1;height:16px;margin-top:0}
.grp{display:flex;flex-direction:column;align-items:center;gap:2px;padding:4px 0;border-radius:18px;background:var(--tone);width:42px;margin-top:10px}
.grp button:hover{background:var(--tone2)}
#apps{display:flex;flex-direction:column;align-items:center;gap:5px;margin-top:12px}
#apps button{width:38px;height:38px;animation:pop .4s var(--emph)}
#apps img{width:26px;height:26px;transition:transform .25s var(--emph)}
#apps button:hover img{transform:scale(1.12)}
#apps button.on{background:var(--tone)}
#apps button.on::before{content:"";position:absolute;left:-7px;top:10px;bottom:10px;width:4px;border-radius:4px;background:var(--accent)}
@keyframes pop{from{transform:scale(.6);opacity:0}to{transform:none;opacity:1}}
#title{flex:1;display:flex;align-items:center;justify-content:center;overflow:hidden;margin:10px 0}
#title span{writing-mode:vertical-rl;transform:rotate(180deg);font:600 12.5px "Segoe UI Variable Text";letter-spacing:.04em;color:var(--dim);white-space:nowrap;
 max-height:100%;overflow:hidden;text-overflow:ellipsis;transition:opacity .25s}
#eq{display:flex;gap:2px;align-items:flex-end;height:14px;margin:4px 0 2px;opacity:0;transition:opacity .3s}
body.playing #eq{opacity:1}
#eq i{width:3px;border-radius:2px;background:var(--accent);height:30%}
body.playing #eq i{animation:eq 1s ease-in-out infinite alternate}
#eq i:nth-child(2){animation-delay:-.4s}#eq i:nth-child(3){animation-delay:-.7s}#eq i:nth-child(4){animation-delay:-.2s}
@keyframes eq{from{height:20%}to{height:100%}}
/* the status icons: filled tonal when on */
#sys button{width:36px;height:34px}
#sys button.on{background:var(--accent);color:var(--paper);border-radius:17px}
#sys button.on:hover{background:var(--accent2)}
#sys button.off{color:var(--dim)}
#vol small{position:absolute;bottom:1px;right:2px;font:700 8.5px "Segoe UI Variable Text";color:var(--dim)}
#clock{font:600 14px "Segoe UI Variable Display";text-align:center;line-height:1.15;margin:12px 0 8px;font-variant-numeric:tabular-nums;cursor:pointer}
#clock small{display:block;font:600 10px "Segoe UI Variable Text";color:var(--dim);margin-top:3px;letter-spacing:.04em}
#power{color:#B4473A}
#tip{position:fixed;left:50px;display:none}
</style></head><body><div id="bar">
 <button id="logo" title="Dashboard"><svg viewBox="0 0 24 24"><path d="M4 11h13v4a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5z"/><path d="M17 12h1.5a2.5 2.5 0 0 1 0 5H17"/><path d="M8 4c0 2 2 2 2 4M12 4c0 2 2 2 2 4"/></svg></button>
 <div id="ws" title="Workspaces (scroll to switch)"></div>
 <div class="grp">
  <button data-tab="home" title="Home"><svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="9" rx="2"/><rect x="14" y="3" width="7" height="5" rx="2"/><rect x="14" y="12" width="7" height="9" rx="2"/><rect x="3" y="16" width="7" height="5" rx="2"/></svg></button>
  <button data-tab="media" title="Music"><svg viewBox="0 0 24 24"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg></button>
  <button data-tab="sys" title="System"><svg viewBox="0 0 24 24"><path d="M3 12h4l3-8 4 16 3-8h4"/></svg></button>
 </div>
 <div id="apps"></div>
 <div id="title"><span id="tt">Desktop</span></div>
 <div id="eq"><i></i><i></i><i></i><i></i></div>
 <div class="grp" id="sys">
  <button id="net" title="Network"><svg viewBox="0 0 24 24"><rect x="4" y="14" width="16" height="6" rx="2"/><path d="M8 14v-3h8v3M12 11V5"/></svg></button>
  <button id="bt" title="Bluetooth"><svg viewBox="0 0 24 24"><path d="M7 7l10 10-5 5V2l5 5L7 17"/></svg></button>
  <button id="night" title="Eye comfort (night light)"><svg viewBox="0 0 24 24"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg></button>
  <button id="vol" title="Volume: click for sliders, scroll to change, right-click to mute"><svg viewBox="0 0 24 24"><path d="M11 5L6 9H3v6h3l5 4z"/><path id="vw" d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg><small id="vn"></small></button>
  <button id="tray" title="Apps running in the background"><svg viewBox="0 0 24 24"><path d="M6 15l6-6 6 6"/></svg></button>
 </div>
 <div id="clock"><span id="hh">00</span><br><span id="mm">00</span><small id="dd"></small></div>
 <button id="power" title="Power"><svg viewBox="0 0 24 24"><path d="M12 3v9"/><path d="M6.3 6.3a8 8 0 1 0 11.4 0"/></svg></button>
</div><script>
const $=s=>document.querySelector(s);let api=null;
const WIFI='<svg viewBox="0 0 24 24"><path d="M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0M2 9a15 15 0 0 1 20 0"/><circle cx="12" cy="19.5" r="1"/></svg>';
const WIRED='<svg viewBox="0 0 24 24"><rect x="4" y="14" width="16" height="6" rx="2"/><path d="M8 14v-3h8v3M12 11V5"/></svg>';
const NONET='<svg viewBox="0 0 24 24"><path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0"/><path d="M3 3l18 18"/></svg>';
async function colors(){try{const c=await api.colors();for(const k in c)document.documentElement.style.setProperty("--"+k,c[k])}catch(e){}}
// the clock reads the time itself every second and catches up the moment the page wakes, so it never stalls
function clock(){const d=new Date();const h=String(d.getHours()).padStart(2,"0"),m=String(d.getMinutes()).padStart(2,"0");
 if($("#hh").textContent!==h)$("#hh").textContent=h;if($("#mm").textContent!==m)$("#mm").textContent=m;
 const dd=d.toLocaleDateString(undefined,{weekday:"short"}).toUpperCase()+" "+d.getDate();if($("#dd").textContent!==dd)$("#dd").textContent=dd}
async function status(){try{const s=await api.status();const t=(s.app||s.title||"Desktop");if($("#tt").textContent!==t){$("#tt").style.opacity=0;setTimeout(()=>{$("#tt").textContent=t;$("#tt").style.opacity=1},200)}
 document.body.classList.toggle("playing",s.playing)}catch(e){}}
let wsKey="",netKind="";
async function system(){try{const s=await api.system();
 if(s.net.kind!==netKind){netKind=s.net.kind;$("#net").innerHTML=s.net.kind==="wifi"?WIFI:s.net.kind==="wired"?WIRED:NONET}
 $("#net").title=s.net.kind==="none"?"Offline":"Connected: "+s.net.name;
 $("#bt").classList.toggle("on",s.bt===true);$("#bt").classList.toggle("off",s.bt===null);$("#bt").title=s.bt===null?"No Bluetooth":"Bluetooth "+(s.bt?"on":"off");
 $("#night").classList.toggle("on",s.night===true);
 $("#vn").textContent=s.muted?"":s.vol;$("#vw").style.display=s.muted||s.vol===0?"none":"";$("#vol").classList.toggle("off",s.muted);
 const k=s.ws.count+":"+s.ws.current;if(k!==wsKey){wsKey=k;const box=$("#ws");box.replaceChildren(...Array.from({length:s.ws.count},(_,i)=>{const e=document.createElement("i");
   e.classList.toggle("on",i===s.ws.current);e.title="Workspace "+(i+1);e.onclick=()=>{api.workspace(i);setTimeout(system,350)};return e}));
  const plus=document.createElement("b");plus.textContent="+";plus.title="New workspace";plus.onclick=()=>{api.new_workspace();setTimeout(system,500)};box.append(plus)}
 }catch(e){}}
$("#ws").addEventListener("wheel",e=>{const on=[...$("#ws").querySelectorAll("i")].findIndex(x=>x.classList.contains("on"));api.workspace(on+(e.deltaY>0?1:-1));setTimeout(system,350)},{passive:true});
$("#logo").onclick=()=>api.dashboard("");$("#clock").onclick=()=>api.dashboard("home");$("#power").onclick=()=>api.side("controls");
document.querySelectorAll("[data-tab]").forEach(b=>b.onclick=()=>api.dashboard(b.dataset.tab));
$("#net").onclick=()=>api.network();
$("#bt").onclick=()=>{if($("#bt").classList.contains("off"))return;const on=!$("#bt").classList.contains("on");$("#bt").classList.toggle("on",on);api.bluetooth(on)};
$("#night").onclick=()=>{const on=!$("#night").classList.contains("on");$("#night").classList.toggle("on",on);api.night(on)};
$("#vol").onclick=()=>api.side("controls");
$("#vol").oncontextmenu=e=>{e.preventDefault();api.volume("mute");setTimeout(system,120)};
$("#vol").addEventListener("wheel",e=>{api.volume(e.deltaY<0?2:-2);setTimeout(system,80)},{passive:true});
$("#tray").onclick=()=>api.side("apps");
let appsKey="";
async function apps(){try{const a=await api.apps();const key=a.map(x=>x.id+(x.active?"*":"")).join("|");if(key===appsKey)return;appsKey=key;
 const box=$("#apps"),old=new Map([...box.children].map(b=>[b.dataset.id,b]));box.replaceChildren(...a.map(x=>{let b=old.get(x.id);
  if(!b){b=document.createElement("button");b.dataset.id=x.id;b.innerHTML=x.icon?`<img src="${x.icon}">`:`<b>${(x.name||"?")[0]}</b>`}
  b.title=x.name;b.dataset.hwnd=x.hwnd;b.classList.toggle("on",x.active);b.onclick=()=>api.focus(b.dataset.hwnd);return b}))}catch(e){}}
document.addEventListener("visibilitychange",()=>{if(!document.hidden){clock();status();system()}});
window.addEventListener("pywebviewready",()=>{api=pywebview.api;colors();clock();status();apps();system();
 setInterval(clock,1000);setInterval(status,1500);setInterval(apps,1500);setInterval(system,2000)});
</script></body></html>"""
