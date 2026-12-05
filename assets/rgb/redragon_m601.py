"""Set the Redragon M601-RGB (USB 258A:1007) to a 5-LED theme gradient on Windows.

Protocol from so1der/m601 (Linux/pyusb), ported to Windows HID (pip install --user hidapi).
This file is a derivative work of so1der/m601 and is licensed under GPL-3.0 (not the repo's MIT licence).
Only lighting bytes change: DPI and button blocks are read and written back untouched.
The colours are stored in the mouse itself, so nothing needs to keep running.

  python redragon_m601.py                 # coffee gradient (or colours written by theme.py)
  python redragon_m601.py --restore       # put back the settings saved before the first write
"""
import ctypes, json, os, sys
from ctypes import wintypes
import hid

VID, PID = 0x258A, 0x1007
BACKUP = os.path.join(os.environ["LOCALAPPDATA"], "Espresso", "m601-backup.json")
# 5 LED colours, LED-tuned coffee gradient (theme.py re-tints these tuples)
LEDS = [(110, 38, 6), (170, 66, 14), (210, 92, 22), (255, 160, 70), (255, 214, 150)]
STEADY = (255, 160, 70)
COLORFUL_STEADY = 6

class _Caps(ctypes.Structure):
    _fields_ = [("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort), ("I", ctypes.c_ushort),
                ("O", ctypes.c_ushort), ("F", ctypes.c_ushort), ("R", ctypes.c_ushort * 27)]

def _feature_len(path):
    k32, hdll = ctypes.windll.kernel32, ctypes.windll.hid
    k32.CreateFileW.restype = wintypes.HANDLE
    h = k32.CreateFileW(path.decode(), 0, 3, None, 3, 0, None)
    pp, caps = ctypes.c_void_p(), _Caps()
    if hdll.HidD_GetPreparsedData(h, ctypes.byref(pp)):
        hdll.HidP_GetCaps(pp, ctypes.byref(caps)); hdll.HidD_FreePreparsedData(pp)
    k32.CloseHandle(h)
    return caps.F

class M601:
    """Windows splits the mouse into HID collections: report 5 (6 bytes, commands) and report 4 (520 bytes, data)."""
    def __init__(self):
        p5 = p4 = None
        for d in hid.enumerate(VID, PID):
            if d["interface_number"] == 1:
                n = _feature_len(d["path"])
                p5 = d["path"] if n == 6 else p5
                p4 = d["path"] if n == 520 else p4
        if not (p5 and p4):
            raise SystemExit("Redragon M601 not found (USB 258A:1007).")
        self.cmd, self.data = hid.device(), hid.device()
        self.cmd.open_path(p5); self.data.open_path(p4)

    def read(self, sel):
        self.cmd.send_feature_report(bytes([5, sel, 0, 0, 0, 0]))
        b = list(self.data.get_feature_report(4, 520))
        if not b or b[0] != 4 or b[1] != sel:
            raise SystemExit(f"Unexpected reply for block {sel:#x}; nothing written.")
        return b + [0] * (520 - len(b))

    def write(self, sel, buttons, settings):        # same order as the original tool
        self.cmd.send_feature_report(bytes([5, sel, 0, 0, 0, 0]))
        self.data.get_feature_report(4, 520)
        self.data.send_feature_report(bytes(buttons))
        self.data.send_feature_report(bytes(settings))

    def close(self):
        self.cmd.close(); self.data.close()

def main():
    m = M601()
    try:
        blocks = {mode: {"settings": m.read(mode), "buttons": m.read(mode + 1)} for mode in (0x11, 0x21)}
        if "--restore" in sys.argv:
            saved = json.load(open(BACKUP))
            for mode in (0x11, 0x21):
                s = saved[str(mode)]
                m.write(mode, s["buttons"], s["settings"])
            print("Restored the original mouse settings.")
            return
        if not os.path.exists(BACKUP):
            os.makedirs(os.path.dirname(BACKUP), exist_ok=True)
            json.dump({str(k): v for k, v in blocks.items()}, open(BACKUP, "w"))
        for mode, b in blocks.items():
            s = b["settings"][:]
            s[53] = COLORFUL_STEADY
            s[57:60] = STEADY
            s[86:101] = [c for led in LEDS for c in led]
            m.write(mode, b["buttons"], s)
        # verify
        ok = all(m.read(mode)[53] == COLORFUL_STEADY for mode in (0x11, 0x21))
        print("Mouse lighting set." if ok else "Wrote settings but the read-back differs.")
    finally:
        m.close()

if __name__ == "__main__":
    main()
