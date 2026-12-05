"""Double-click the Seelen top bar to toggle "clear glass" mode (Omarchy-style).

A low-level mouse hook watches left clicks inside each monitor's reserved top-bar strip.
Two clicks within the system double-click time flip the mode by adding/removing a small
CSS block in the live Seelen theme; Seelen hot-reloads it and the glass fades in 0.45 s.
State: ~/.config/espresso/topbar-mode ("clear" or "glass"). Runs hidden via pythonw.
"""
import ctypes, os, threading, time
from ctypes import wintypes

u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))          # physical pixels

HOME = os.path.expanduser("~")
STATE = os.path.join(HOME, ".config", "espresso", "topbar-mode")
CSS = os.path.join(os.environ["APPDATA"], "com.seelen.seelen-ui", "themes", "espresso", "styles", "toolbar.css")
SKILL_CLEAR = next((p for p in (
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "topbar-clear.css"),
    os.path.join(os.environ["LOCALAPPDATA"], "Espresso", "app", "assets", "seelen", "theme", "topbar-clear.css"),
    os.path.join(HOME, ".claude", "skills", "espresso-mac-rice", "assets", "seelen", "theme", "topbar-clear.css"),
) if os.path.exists(p)), "")
START, END = "/* >>> espresso clear top bar >>>", "/* <<< espresso clear top bar <<< */"

WH_MOUSE_LL, WM_LBUTTONDOWN = 14, 0x0201

class MSLL(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("extra", ctypes.c_void_p)]

class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
u32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
u32.CallNextHookEx.restype = ctypes.c_ssize_t
u32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, ctypes.c_void_p, wintypes.DWORD]
u32.SetWindowsHookExW.restype = ctypes.c_void_p
u32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
u32.MonitorFromPoint.restype = ctypes.c_void_p
u32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]

DBL_MS = u32.GetDoubleClickTime()
DBL_PX = max(u32.GetSystemMetrics(36), 8)       # SM_CXDOUBLECLK
last = {"t": 0, "x": -9999, "y": -9999}

def in_top_bar(x, y):
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    u32.GetMonitorInfoW(u32.MonitorFromPoint(wintypes.POINT(x, y), 2), ctypes.byref(mi))
    strip = mi.rcWork.top - mi.rcMonitor.top or 48         # reserved height = bar + margin
    return mi.rcMonitor.top <= y < mi.rcMonitor.top + strip

def toggle():
    try:
        mode = open(STATE).read().strip() if os.path.exists(STATE) else "glass"
        mode = "glass" if mode == "clear" else "clear"
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        open(STATE, "w").write(mode)
        css = open(CSS, encoding="utf-8").read()
        if START in css:
            css = css[:css.index(START)].rstrip() + "\n" + css[css.index(END) + len(END):].lstrip()
        if mode == "clear":
            css = css.rstrip() + "\n\n" + open(SKILL_CLEAR, encoding="utf-8").read().strip() + "\n"
        open(CSS, "w", encoding="utf-8").write(css)
    except Exception:
        pass

@HOOKPROC
def hook(n, wparam, lparam):
    if n == 0 and wparam == WM_LBUTTONDOWN:
        info = ctypes.cast(lparam, ctypes.POINTER(MSLL)).contents
        x, y, t = info.pt.x, info.pt.y, info.time
        if (t - last["t"] <= DBL_MS and abs(x - last["x"]) <= DBL_PX and abs(y - last["y"]) <= DBL_PX
                and in_top_bar(x, y)):
            last["t"] = 0
            threading.Thread(target=toggle, daemon=True).start()   # keep the hook instant
        else:
            last.update(t=t, x=x, y=y)
    return u32.CallNextHookEx(None, n, wparam, lparam)

def main():
    k32.CreateMutexW(None, False, "EspressoTopbarToggle")
    if k32.GetLastError() == 183:          # already running
        return
    h = u32.SetWindowsHookExW(WH_MOUSE_LL, hook, None, 0)
    msg = wintypes.MSG()
    while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        u32.TranslateMessage(ctypes.byref(msg)); u32.DispatchMessageW(ctypes.byref(msg))
    u32.UnhookWindowsHookEx(h)

if __name__ == "__main__":
    main()
