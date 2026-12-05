"""Espresso Now Playing: a media popup for the dock's media chip + synced lyrics on the desktop.

Runs at login as `Espresso.exe --media`.
- Hover, click or tap the media chip in the dock: a glass card opens above it with album art, a seek bar
  (click or drag to jump anywhere), previous / play-pause / next.
- The "Espresso\\Lyrics" Rainmeter widget shows the current line, the one before and the one after.
Works with any player that shows up in Windows' media controls (Spotify, browsers, Apple Music, ...).
Lyrics come from lrclib.net (free, no account): only the song's title, artist, album and length are sent.
"""
import asyncio, ctypes, ctypes.wintypes as W, base64, json, os, re, sys, threading, time, urllib.parse, urllib.request
from datetime import datetime, timezone

try:  # physical pixels everywhere (cursor, UI Automation, window positions); must run before any UI starts
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    pass

user32, shcore = ctypes.windll.user32, ctypes.windll.shcore
LOCAL, APPDATA = os.environ["LOCALAPPDATA"], os.environ["APPDATA"]
TITLE = "Espresso Now Playing"
CARD_W, CARD_H = 420, 184          # logical size of the popup
LEAD = 0.25                        # show each lyric line slightly early (players report position late)

# ----------------------------------------------------------------- media session (Windows GSMTC)
class Media:
    def __init__(self):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as M
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.mgr = self.call(M.request_async()).result(15)
        self.state = {"active": False}
        self.art = (None, None)
        threading.Thread(target=self._poll, daemon=True).start()

    def call(self, coro):
        return asyncio.run_coroutine_threadsafe(self._wrap(coro), self.loop)

    @staticmethod
    async def _wrap(aw):
        return await aw

    def _poll(self):
        while True:
            try:
                self.call(self._refresh()).result(5)
            except Exception:
                pass
            time.sleep(0.5)

    async def _refresh(self):
        s = self.mgr.get_current_session()
        if not s:
            self.state = {"active": False}; return
        p = await s.try_get_media_properties_async()
        t, pb = s.get_timeline_properties(), s.get_playback_info()
        playing = int(pb.playback_status) == 4
        dur = max(0.0, (t.end_time - t.start_time).total_seconds())
        pos = (t.position - t.start_time).total_seconds()
        if playing and t.last_updated_time.year > 1700:
            pos += (datetime.now(timezone.utc) - t.last_updated_time).total_seconds()
        if dur:
            pos = max(0.0, min(pos, dur))
        key = f"{p.artist}|{p.title}"
        if self.art[0] != key:
            self.art = (key, await self._thumb(p))
        c = pb.controls
        self.state = dict(active=True, key=key, title=p.title or "", artist=p.artist or "", album=p.album_title or "",
                          pos=pos, dur=dur, playing=playing, at=time.time(),
                          can_seek=bool(c.is_playback_position_enabled and dur),
                          can_next=bool(c.is_next_enabled), can_prev=bool(c.is_previous_enabled))

    @staticmethod
    async def _thumb(p):
        try:
            from winrt.windows.storage.streams import Buffer, InputStreamOptions
            st = await p.thumbnail.open_read_async()
            buf = Buffer(st.size)
            await st.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
            return f"data:{st.content_type or 'image/png'};base64," + base64.b64encode(bytes(buf)).decode()
        except Exception:
            return None

    def now(self):
        st = dict(self.state)
        if st.get("active") and st["playing"]:
            st["pos"] = min(st["pos"] + time.time() - st["at"], st["dur"] or 1e9)
        return st

    def act(self, name, value=None):
        async def go():
            s = self.mgr.get_current_session()
            if not s:
                return
            if name == "toggle": await s.try_toggle_play_pause_async()
            elif name == "next": await s.try_skip_next_async()
            elif name == "prev": await s.try_skip_previous_async()
            elif name == "seek":
                start = s.get_timeline_properties().start_time.total_seconds()
                await s.try_change_playback_position_async(int((start + float(value)) * 10_000_000))
            await asyncio.sleep(0.15)
            await self._refresh()
        try:
            self.call(go()).result(5)
        except Exception:
            pass

# ----------------------------------------------------------------- lyrics (lrclib.net) -> Rainmeter
class COPYDATA(ctypes.Structure):
    _fields_ = [("dwData", ctypes.c_size_t), ("cbData", W.DWORD), ("lpData", ctypes.c_void_p)]

user32.SendMessageTimeoutW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, ctypes.c_void_p]
user32.FindWindowW.restype = W.HWND

def bang(cmd):
    """Send bangs straight to Rainmeter (WM_COPYDATA): no process start, never launches Rainmeter."""
    hwnd = user32.FindWindowW("DummyRainWClass", None)
    if not hwnd:
        return False
    buf = ctypes.create_unicode_buffer(cmd)
    cds = COPYDATA(1, ctypes.sizeof(buf), ctypes.cast(buf, ctypes.c_void_p))
    user32.SendMessageTimeoutW(hwnd, 0x4A, 0, ctypes.addressof(cds), 2, 2000, None)
    return True

def clean(s):
    """Text safe inside a Rainmeter bang."""
    return (s or "").replace('"', "”").replace("[", "(").replace("]", ")").replace("#", "＃").strip()

def lrc_lines(text):
    out = []
    for line in (text or "").splitlines():
        stamps = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", line)
        words = re.sub(r"\[[^\]]*\]", "", line).strip()
        out += [(int(m) * 60 + float(s), words) for m, s in stamps]
    return sorted(out)

def tidy(title, artist):
    """Undo common browser/YouTube noise: 'Artist - Song (Official Video)' by 'ArtistVEVO'."""
    artist = re.sub(r"\s*(VEVO|- Topic)$", "", artist or "", flags=re.I).strip()
    title = re.sub(r"\s*[\(\[][^\)\]]*(official|lyric|video|audio|visuali[sz]er|remaster|hd|4k)[^\)\]]*[\)\]]", "", title or "", flags=re.I).strip()
    if " - " in title and (not artist or title.lower().startswith(artist.lower())):
        artist, title = [x.strip() for x in title.split(" - ", 1)]
    return title, artist

def fetch_lyrics(st):
    title, artist = tidy(st["title"], st["artist"])
    if not title:
        return []
    ua = {"User-Agent": "Espresso (github.com/Alrayyanumar56/espresso-mac-rice)"}
    def get(url):
        return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=10))
    try:
        q = dict(track_name=title, artist_name=artist.split(",")[0].strip())
        if st.get("album"): q["album_name"] = st["album"]
        if st.get("dur"): q["duration"] = round(st["dur"])
        d = get("https://lrclib.net/api/get?" + urllib.parse.urlencode(q))
        if d.get("syncedLyrics"):
            return lrc_lines(d["syncedLyrics"])
    except Exception:
        pass
    try:
        res = get("https://lrclib.net/api/search?" + urllib.parse.urlencode(dict(q=f"{artist} {title}".strip())))
        res = [r for r in res if r.get("syncedLyrics")]
        if st.get("dur"):
            res.sort(key=lambda r: abs((r.get("duration") or 0) - st["dur"]))
        return lrc_lines(res[0]["syncedLyrics"]) if res else []
    except Exception:
        return []

class Lyrics:
    CFG = r"Espresso\Lyrics"

    def __init__(self, media):
        self.m, self.key, self.lines, self.cache, self.shown = media, None, [], {}, None
        self.skin = os.path.join(sys.modules["theme"].documents(), "Rainmeter", "Skins", "Espresso", "Lyrics", "Lyrics.ini")
        self.stamp = None
        threading.Thread(target=self._run, daemon=True).start()

    def push(self, song="", prev="", cur="", nxt=""):
        sig = (song, prev, cur, nxt)
        if sig == self.shown:
            return
        c = self.CFG
        ok = bang("".join(f'[!SetVariable {k} "{clean(v)}" "{c}"]' for k, v in
                          (("Song", song), ("Prev", prev), ("Cur", cur), ("Next", nxt))) +
                  f'[!UpdateMeter * "{c}"][!Redraw "{c}"]')
        self.shown = sig if ok else None

    def place_once(self):
        """First run only: load the widget centred low on the main screen. Later the user's own position is kept."""
        ini = os.path.join(APPDATA, "Rainmeter", "Rainmeter.ini")
        try:
            if "[Espresso\\Lyrics]" in open(ini, encoding="utf-16", errors="ignore").read():
                return
        except OSError:
            return
        if os.path.exists(self.skin) and bang(f'[!ActivateConfig "{self.CFG}" "Lyrics.ini"]'):
            time.sleep(1.5)
            bang(f'[!SetWindowPosition "50%" "64%" "50%" "0%" "{self.CFG}"][!ZPos "-2" "{self.CFG}"]')

    def _run(self):
        time.sleep(3)
        self.place_once()
        while True:
            try:
                self.tick()
            except Exception:
                pass
            time.sleep(0.1)

    def tick(self):
        try:  # theme switches rebuild the skin, which wipes its text: push again
            stamp = (os.path.getmtime(self.skin), user32.FindWindowW("DummyRainWClass", None))
        except OSError:
            stamp = None
        if stamp != self.stamp:
            self.stamp, self.shown = stamp, None
        st = self.m.now()
        if not st.get("active") or not st["title"]:
            self.key = None; return self.push()
        if st["key"] != self.key:
            self.key, self.lines = st["key"], self.cache.get(st["key"], [])
            if st["key"] not in self.cache:
                def load(k=st["key"], s=st):
                    self.cache[k] = fetch_lyrics(s)
                    if self.key == k: self.lines = self.cache[k]
                threading.Thread(target=load, daemon=True).start()
        song = f"♪  {st['title']}" + (f"  ·  {st['artist']}" if st["artist"] else "")
        L = self.lines
        if not L:
            return self.push(song)
        p = st["pos"] + LEAD
        i = max((n for n, (t, _) in enumerate(L) if t <= p), default=-1)
        line = lambda n: (L[n][1] or "♪") if 0 <= n < len(L) else ""
        self.push(song, line(i - 1), line(i) if i >= 0 else "♪", line(i + 1))

# ----------------------------------------------------------------- dock chip finder (UI Automation)
class Chip:
    """Finds Seelen UI's dock media chip: a wide button in a 'Dock/Taskbar' window with a song title in it."""
    def __init__(self):
        import clr
        for asm in ("UIAutomationTypes", "UIAutomationClient"):   # WPF assemblies need their full name
            clr.AddReference(f"{asm}, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35")
        from System.Windows.Automation import AutomationElement as AE, TreeScope, PropertyCondition, ControlType
        self.AE, self.TS, self.PC, self.CT = AE, TreeScope, PropertyCondition, ControlType
        self.chips = []          # [(rect, [button rects], dock hwnd)]
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                self.chips = self.find()
            except Exception:
                self.chips = []
            time.sleep(1.5)

    def find(self):
        AE, TS, PC, CT = self.AE, self.TS, self.PC, self.CT
        out = []
        docks = AE.RootElement.FindAll(TS.Children, PC(AE.NameProperty, "Dock/Taskbar"))
        for d in docks:
            for b in d.FindAll(TS.Descendants, PC(AE.ControlTypeProperty, CT.Button)):
                r = b.Current.BoundingRectangle
                if b.Current.IsOffscreen or r.Height < 16 or r.Width < r.Height * 2.2:   # hidden dock: skip
                    continue
                if b.FindFirst(TS.Descendants, PC(AE.ControlTypeProperty, CT.Text)) is None:
                    continue
                inner = [x.Current.BoundingRectangle for x in b.FindAll(TS.Descendants, PC(AE.ControlTypeProperty, CT.Button))]
                rect = lambda q: (int(q.X), int(q.Y), int(q.X + q.Width), int(q.Y + q.Height))
                out.append((rect(r), [rect(q) for q in inner], int(d.Current.NativeWindowHandle)))
        return out

# ----------------------------------------------------------------- popup window
def inside(pt, r, pad=0):
    return r[0] - pad <= pt[0] < r[2] + pad and r[1] - pad <= pt[1] < r[3] + pad

def cursor():
    p = W.POINT(); user32.GetCursorPos(ctypes.byref(p)); return (p.x, p.y)

def scale_at(pt):
    mon = user32.MonitorFromPoint(W.POINT(*pt), 2)
    dx, dy = ctypes.c_uint(), ctypes.c_uint()
    try:
        shcore.GetDpiForMonitor(mon, 0, ctypes.byref(dx), ctypes.byref(dy)); return dx.value / 96
    except Exception:
        return 1.0

def monitor_rect(pt):
    class MI(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT), ("rcWork", W.RECT), ("dwFlags", W.DWORD)]
    mi = MI(); mi.cbSize = ctypes.sizeof(MI)
    user32.GetMonitorInfoW(user32.MonitorFromPoint(W.POINT(*pt), 2), ctypes.byref(mi))
    r = mi.rcMonitor; return (r.left, r.top, r.right, r.bottom)

user32.WindowFromPoint.argtypes = [W.POINT]; user32.WindowFromPoint.restype = W.HWND
user32.GetAncestor.restype = W.HWND
user32.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]

class Api:
    def __init__(self, media):
        self._m = media
    def state(self):
        return self._m.now()
    def art(self):
        return self._m.art[1]
    def toggle(self): self._m.act("toggle")
    def next(self): self._m.act("next")
    def prev(self): self._m.act("prev")
    def seek(self, sec): self._m.act("seek", sec)
    def colors(self):
        th = sys.modules["theme"]
        key = th.read(th.STATE).strip() if os.path.exists(th.STATE) else "espresso"
        T = th.Tint(th.THEMES.get(key, th.THEMES["espresso"]))
        return {k: "#" + T.hex6(v) for k, v in
                dict(deep="120C09", panel="1A120E", line="3B271B", accent="C8A27A", cream="EADBC8", muted="9A8270").items()}

class Popup:
    def __init__(self, win, chip):
        self.win, self.chip = win, chip
        self.hwnd, self.visible, self.mode, self.rect = None, False, None, (0, 0, 0, 0)

    def show(self, chip_rect, mode):
        if not self.hwnd:
            self.hwnd = user32.FindWindowW(None, TITLE)
            if self.hwnd:  # no taskbar button / Alt+Tab entry, rounded corners
                GWL_EXSTYLE = -20
                user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, (user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE) | 0x80) & ~0x40000)
                pref = ctypes.c_int(2)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(self.hwnd, 33, ctypes.byref(pref), 4)
        cx = (chip_rect[0] + chip_rect[2]) // 2
        s = scale_at((cx, chip_rect[1]))
        w, h = round(CARD_W * s), round(CARD_H * s)
        mon = monitor_rect((cx, chip_rect[1]))
        x = max(mon[0] + 8, min(cx - w // 2, mon[2] - w - 8))
        y = max(mon[1] + 8, chip_rect[1] - h - round(66 * s))   # clear of Seelen's own tooltip
        self.rect, self.mode = (x, y, x + w, y + h), mode
        if self.hwnd:
            user32.SetWindowPos(self.hwnd, W.HWND(-1), x, y, w, h, 0x0010 | 0x0040)  # TOPMOST, NOACTIVATE, SHOW
        if not self.visible:
            self.win.show()
            self.win.evaluate_js("window.opening && opening()")
        self.visible = True

    def hide(self):
        if self.visible:
            self.win.hide()
        self.visible, self.mode = False, None

    def loop(self):
        hover_since, last_in, was_down = None, 0, False
        while True:
            time.sleep(1 / 30)
            pt = cursor()
            down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
            pressed, was_down = down and not was_down, down
            hit = None
            for rect, buttons, dock in self.chip.chips:
                if inside(pt, rect):
                    hit = (rect, buttons); break
            on_card = self.visible and inside(pt, self.rect, 4)
            if hit:
                rect, buttons = hit
                on_btn = any(inside(pt, b) for b in buttons)
                if pressed and not on_btn:      # click / tap the chip: open and keep open, or close
                    if self.mode == "pinned":
                        self.hide()
                    else:
                        self.show(rect, "pinned")
                    hover_since = None
                    continue
                hover_since = hover_since or time.time()
                if not self.visible and time.time() - hover_since > 0.35:
                    self.show(rect, "hover")
                last_in = time.time()
                continue
            hover_since = None
            if not self.visible:
                continue
            if on_card or self._in_gap(pt):
                last_in = time.time()
            elif self.mode == "hover" and time.time() - last_in > 0.45:
                self.hide()
            elif self.mode == "pinned" and pressed:
                self.hide()

    def _in_gap(self, pt):
        """The strip between the card and the chip, so moving from one to the other doesn't close it."""
        x0, y0, x1, y1 = self.rect
        return x0 <= pt[0] < x1 and y1 <= pt[1] < y1 + 150

HTML = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
:root{--deep:#120C09;--panel:#1A120E;--line:#3B271B;--accent:#C8A27A;--cream:#EADBC8;--muted:#9A8270}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;overflow:hidden;background:var(--panel);color:var(--cream);font-family:"Segoe UI Variable Text","Segoe UI",sans-serif;
 user-select:none;-webkit-user-select:none}
body{background:radial-gradient(420px 220px at 0% 0%,color-mix(in srgb,var(--accent) 22%,transparent),transparent 70%),
 linear-gradient(180deg,color-mix(in srgb,var(--cream) 7%,var(--panel)),var(--deep))}
#wrap{display:flex;gap:16px;padding:16px;height:100%;transition:opacity .18s,transform .28s cubic-bezier(.16,1,.3,1)}
#wrap.in{opacity:0;transform:translateY(8px) scale(.98)}
#art{width:152px;height:152px;flex:none;border-radius:14px;background:var(--line) center/cover no-repeat;
 box-shadow:0 8px 24px -8px #000c,inset 0 0 0 1px color-mix(in srgb,var(--cream) 12%,transparent)}
#info{flex:1;min-width:0;display:flex;flex-direction:column}
#title{font:600 16px "Segoe UI Variable Display","Segoe UI";white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:4px}
#artist{font-size:12.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:3px}
#bar{margin-top:auto;position:relative;height:18px;cursor:pointer;touch-action:none}
#bar .track{position:absolute;left:0;right:0;top:7px;height:4px;border-radius:4px;background:color-mix(in srgb,var(--cream) 18%,transparent)}
#bar .fill{position:absolute;left:0;top:7px;height:4px;border-radius:4px;background:var(--accent)}
#bar .knob{position:absolute;top:3px;width:12px;height:12px;margin-left:-6px;border-radius:50%;background:var(--cream);
 box-shadow:0 1px 4px #000a;transform:scale(0);transition:transform .15s}
#bar:hover .knob,#bar.drag .knob{transform:scale(1)}
#bar:hover .track,#bar.drag .track{top:6px;height:6px}#bar:hover .fill,#bar.drag .fill{top:6px;height:6px}
#bar.off{pointer-events:none;opacity:.5}
#times{display:flex;justify-content:space-between;font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums;margin-top:1px}
#ctl{display:flex;justify-content:center;align-items:center;gap:18px;margin-top:8px}
button{all:unset;cursor:pointer;display:grid;place-items:center;border-radius:50%;color:var(--cream);transition:transform .12s,background .15s}
button:hover{background:color-mix(in srgb,var(--cream) 10%,transparent)}button:active{transform:scale(.9)}
button.sm{width:36px;height:36px}button.big{width:44px;height:44px;background:var(--cream);color:var(--deep)}
button.big:hover{background:var(--cream);filter:brightness(1.08)}
button:disabled{opacity:.35;pointer-events:none}
svg{width:18px;height:18px;fill:currentColor}button.big svg{width:20px;height:20px}
#empty{position:absolute;inset:0;display:none;place-items:center;color:var(--muted);font-size:13px}
body.none #wrap{display:none}body.none #empty{display:grid}
</style></head><body>
<div id="wrap" class="in">
 <div id="art"></div>
 <div id="info">
  <div id="title">&nbsp;</div><div id="artist">&nbsp;</div>
  <div id="bar"><div class="track"></div><div class="fill"></div><div class="knob"></div></div>
  <div id="times"><span id="cur">0:00</span><span id="dur">0:00</span></div>
  <div id="ctl">
   <button class="sm" id="prev" title="Previous"><svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9.5 12z"/></svg></button>
   <button class="big" id="pp" title="Play / pause"><svg viewBox="0 0 24 24"><path id="ppi" d="M7 4.5v15l13-7.5z"/></svg></button>
   <button class="sm" id="next" title="Next"><svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l10.5-7z"/></svg></button>
  </div>
 </div>
</div>
<div id="empty">Nothing is playing</div>
<script>
const $=s=>document.querySelector(s), PLAY="M7 4.5v15l13-7.5z", PAUSE="M6 4.5h4.2v15H6zM13.8 4.5H18v15h-4.2z";
let st={active:false}, t0=0, artKey=null, dragging=false, dragPos=0, api=null;
const fmt=s=>{s=Math.max(0,Math.floor(s||0));const h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=String(s%60).padStart(2,"0");return h?`${h}:${String(m).padStart(2,"0")}:${x}`:`${m}:${x}`};
function pos(){return dragging?dragPos:Math.min(st.dur||0,st.pos+(st.playing?(performance.now()-t0)/1000:0))}
function draw(){
 if(st.active){const p=pos(),f=st.dur?p/st.dur*100:0;$(".fill").style.width=f+"%";$(".knob").style.left=f+"%";$("#cur").textContent=fmt(p)}
 requestAnimationFrame(draw)}
async function poll(){
 try{const s=await api.state();st=s;t0=performance.now();
  document.body.classList.toggle("none",!s.active);
  if(s.active){$("#title").textContent=s.title||"Unknown";$("#artist").textContent=[s.artist,s.album].filter(Boolean).join(" · ")||" ";
   $("#dur").textContent=s.dur?fmt(s.dur):"";$("#ppi").setAttribute("d",s.playing?PAUSE:PLAY);
   $("#bar").classList.toggle("off",!s.can_seek);$("#next").disabled=!s.can_next;$("#prev").disabled=!s.can_prev;
   if(s.key!==artKey){artKey=s.key;const a=await api.art();$("#art").style.backgroundImage=a?`url("${a}")`:"none"}}
 }catch(e){}
 setTimeout(poll,document.hidden?1500:400)}
async function colors(){try{const c=await api.colors();for(const k in c)document.documentElement.style.setProperty("--"+k,c[k])}catch(e){}}
window.opening=()=>{api=api||(window.pywebview&&pywebview.api);if(!api)return;colors();const w=$("#wrap");w.classList.add("in");setTimeout(()=>w.classList.remove("in"),40);poll()};
const bar=$("#bar");
function at(e){const r=bar.getBoundingClientRect();return Math.max(0,Math.min(1,(e.clientX-r.left)/r.width))*(st.dur||0)}
bar.addEventListener("pointerdown",e=>{if(!st.can_seek)return;dragging=true;bar.classList.add("drag");bar.setPointerCapture(e.pointerId);dragPos=at(e)});
bar.addEventListener("pointermove",e=>{if(dragging)dragPos=at(e)});
bar.addEventListener("pointerup",async e=>{if(!dragging)return;dragPos=at(e);st.pos=dragPos;t0=performance.now();dragging=false;bar.classList.remove("drag");await api.seek(dragPos)});
$("#pp").onclick=async()=>{st.playing=!st.playing;st.pos=pos();t0=performance.now();$("#ppi").setAttribute("d",st.playing?PAUSE:PLAY);await api.toggle()};
$("#next").onclick=()=>api.next();$("#prev").onclick=()=>api.prev();
window.addEventListener("pywebviewready",()=>{api=pywebview.api;colors();poll();requestAnimationFrame(draw);$("#wrap").classList.remove("in")});
</script></body></html>"""

def main():
    import webview
    media = Media()
    Lyrics(media)
    chip = Chip()
    win = webview.create_window(TITLE, html=HTML, js_api=Api(media), width=CARD_W, height=CARD_H, frameless=True,
                                easy_drag=False, resizable=False, on_top=True, hidden=True, focus=False,
                                background_color="#1A120E", shadow=True)
    pop = Popup(win, chip)
    webview.start(lambda: (time.sleep(1), pop.loop()), gui="edgechromium", private_mode=True)
