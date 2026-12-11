"""Espresso Now Playing: a media card for the dock's music chip + Spotify-style lyrics on the desktop.

Runs at login as `Espresso.exe --media`.
- Hover the music chip in the dock: a small glass card opens above it with the album art, a seek bar
  (click or drag to jump anywhere), previous / play-pause / next.
- Click or tap the chip (or the card's art/title): the playing app (Spotify, the browser, ...) comes to the front.
- The "Espresso\\Lyrics" Rainmeter widget is a Spotify-style lyrics card coloured from the album art.
Works with any player that shows up in Windows' media controls (Spotify, browsers, Apple Music, ...).
Lyrics come from lrclib.net (free, no account): only the song's title, artist, album and length are sent.
"""
import asyncio, ctypes, ctypes.wintypes as W, base64, colorsys, glob, hashlib, io, json, os, re, sys, threading, time
import urllib.parse, urllib.request
from datetime import datetime, timezone

try:  # physical pixels everywhere (cursor, UI Automation, window positions); must run before any UI starts
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    pass

user32, shcore, kernel32 = ctypes.WinDLL("user32"), ctypes.windll.shcore, ctypes.windll.kernel32   # own user32: its argtypes stay here
LOCAL, APPDATA = os.environ["LOCALAPPDATA"], os.environ["APPDATA"]
NP_DIR = os.path.join(LOCAL, "Espresso", "nowplaying")
TITLE = "Espresso Now Playing"
CARD_W, CARD_H = 380, 124          # logical size of the dock card
LEAD = 0.25                        # show each lyric line slightly early (players report position late)

def bar_cfg():
    """Studio's Bar & dock settings (bar.json)."""
    try:
        return json.load(open(os.path.join(os.path.expanduser("~"), ".config", "espresso", "bar.json"), encoding="utf-8"))
    except Exception:
        return {}

user32.GetForegroundWindow.restype = W.HWND
user32.GetWindowLongW.argtypes = [W.HWND, ctypes.c_int]
user32.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
user32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
_busy = [0.0, False]

def busy():
    """True while a full-screen app (a game, a video) is in front. Everything here then backs off, so games get
    the CPU. Checked at most every 2 seconds."""
    now = time.time()
    if now - _busy[0] < 0.4:
        return _busy[1]
    _busy[0], v = now, False
    try:
        h = user32.GetForegroundWindow()
        c = ctypes.create_unicode_buffer(64)
        cloak = ctypes.c_int()
        if h:
            ctypes.windll.dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(cloak), 4)
        if h and user32.IsWindowVisible(h) and not cloak.value and user32.GetClassNameW(h, c, 64)                 and c.value not in ("Progman", "WorkerW", "Shell_TrayWnd", "Windows.UI.Core.CoreWindow"):
            r = W.RECT(); user32.GetWindowRect(h, ctypes.byref(r))
            m = monitor_rect(((r.left + r.right) // 2, (r.top + r.bottom) // 2))
            covers = r.left <= m[0] and r.top <= m[1] and r.right >= m[2] and r.bottom >= m[3]
            v = covers and (user32.GetWindowLongW(h, -16) & 0x00C00000) != 0x00C00000     # no title bar: full screen
        if not v:   # Windows' own verdict: 3 = a full-screen Direct3D app (exclusive-mode game), 4 = presenting
            q = ctypes.c_int(); ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(q))
            v = q.value in (3, 4)
    except Exception:
        v = False
    _busy[1] = v
    return v

class DockGuard:
    """Seelen's dock and top bar stay on top of full-screen apps (a video, a game, F11 in a browser). Whenever the
    window in front fills its screen, they're hidden on that screen, and brought back the moment it doesn't."""
    TITLES = ("Dock/Taskbar", "Fancy Toolbar")

    def __init__(self):
        self.hidden = {}                    # hwnd -> True for the windows we hid
        threading.Thread(target=self._run, daemon=True).start()

    def seelen(self):
        out = []
        @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
        def cb(h, _):
            t = ctypes.create_unicode_buffer(64); user32.GetWindowTextW(h, t, 64)
            if t.value in self.TITLES:
                c = ctypes.create_unicode_buffer(32); user32.GetClassNameW(h, c, 32)
                if c.value == "Tauri Window":
                    out.append(h)
            return True
        user32.EnumWindows(cb, 0)
        return out

    def _run(self):
        while True:
            time.sleep(0.25)
            try:
                full = busy()
                mon = None
                if full:
                    h = user32.GetForegroundWindow(); r = W.RECT(); user32.GetWindowRect(h, ctypes.byref(r))
                    mon = monitor_rect(((r.left + r.right) // 2, (r.top + r.bottom) // 2))
                for h in self.seelen():
                    r = W.RECT(); user32.GetWindowRect(h, ctypes.byref(r))
                    on_it = mon and r.left < mon[2] and r.right > mon[0] and r.top < mon[3] and r.bottom > mon[1]
                    if on_it and user32.IsWindowVisible(h):
                        user32.ShowWindow(h, 0); self.hidden[h] = True
                    elif not on_it and self.hidden.pop(h, None):
                        user32.ShowWindow(h, 8)             # SW_SHOWNA: back without taking focus
                for h in list(self.hidden):
                    if not user32.IsWindow(h):
                        self.hidden.pop(h, None)
            except Exception:
                pass

# ----------------------------------------------------------------- media session (Windows GSMTC)
BROWSERS = ("chrome", "msedge", "edge", "firefox", "brave", "opera", "vivaldi", "arc")
class Media:
    def __init__(self):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as M
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.mgr = self.call(M.request_async()).result(15)
        self.state = {"active": False}
        self.art = (None, None, None)      # (track key, data url, raw bytes)
        self.sel, self.started, self.was_playing = None, {}, set()
        threading.Thread(target=self._poll, daemon=True).start()

    def call(self, coro):
        return asyncio.run_coroutine_threadsafe(self._wrap(coro), self.loop)

    @staticmethod
    async def _wrap(aw):
        return await aw

    def _poll(self):
        while True:
            try:
                self.call(self._refresh()).result(6)
            except Exception:
                pass
            time.sleep(0.4)

    def pick(self, sessions):
        """The session to show. Windows' own 'current session' flips to any paused player (say Spotify) for a
        moment whenever another player (YouTube Music in Chrome) changes song, so instead: stay with the player
        that is playing; when one starts playing, follow it; when nothing plays, stay with the last one used."""
        now, playing = time.time(), set()
        for s in sessions:
            app = s.source_app_user_model_id or ""
            try:
                on = int(s.get_playback_info().playback_status) == 4
            except Exception:
                on = False
            if on:
                playing.add(app)
                if app not in self.was_playing:
                    self.started[app] = now          # just started (or resumed): the user is using this one
        self.was_playing = playing
        by_app = {s.source_app_user_model_id or "": s for s in sessions}
        if playing:
            if self.sel not in playing or (max(self.started.get(a, 0) for a in playing) > self.started.get(self.sel, 0) + 0.01
                                           and self.started.get(self.sel, 0) < now - 1.5):
                self.sel = max(playing, key=lambda a: self.started.get(a, 0))
        elif not by_app:
            self.sel = None
        elif self.sel not in by_app:
            cur = self.mgr.get_current_session()
            cid = (cur.source_app_user_model_id or "") if cur else None
            self.sel = cid if cid in by_app else next(iter(by_app))
        return by_app.get(self.sel)

    def session(self):
        try:
            return {s.source_app_user_model_id or "": s for s in self.mgr.get_sessions()}.get(self.sel) if self.sel else None
        except Exception:
            return None

    async def _music(self):
        """Only music players count: Spotify and YouTube Music (its app, or music.youtube.com in a browser). Not
        YouTube videos, WhatsApp voice notes or anything else that plays sound. A browser tab is YouTube Music
        when it reports an album (YouTube itself never does)."""
        out = []
        for s in self.mgr.get_sessions():
            a = (s.source_app_user_model_id or "").lower()
            if "spotify" in a or "cinhimbnkkaeohfgghhklpknlkffjgod" in a or ("youtube" in a and "music" in a) or "th-ch" in a:
                out.append(s)
            elif any(b in a for b in BROWSERS):
                try:
                    p = await asyncio.wait_for(s.try_get_media_properties_async(), 2)
                    if (p.album_title or "").strip():
                        out.append(s)
                except Exception:
                    pass
        return out

    async def _refresh(self):
        s = self.pick(await self._music())
        if not s:
            self.state = {"active": False}; return
        p = await asyncio.wait_for(s.try_get_media_properties_async(), 3)   # a busy player can stall this call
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
            try:
                raw, ctype = await asyncio.wait_for(self._thumb(p), 3)
            except Exception:
                raw, ctype = None, None
            self.art = (key, f"data:{ctype};base64," + base64.b64encode(raw).decode() if raw else None, raw)
        c = pb.controls
        self.state = dict(active=True, key=key, title=p.title or "", artist=p.artist or "", album=p.album_title or "",
                          pos=pos, dur=dur, playing=playing, at=time.time(), app=s.source_app_user_model_id or "",
                          can_seek=bool(c.is_playback_position_enabled and dur),
                          can_next=bool(c.is_next_enabled), can_prev=bool(c.is_previous_enabled))

    @staticmethod
    async def _thumb(p):
        try:
            from winrt.windows.storage.streams import Buffer, InputStreamOptions
            st = await p.thumbnail.open_read_async()
            buf = Buffer(st.size)
            await st.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
            return bytes(buf), st.content_type or "image/png"
        except Exception:
            return None, None

    def now(self):
        st = dict(self.state)
        if st.get("active") and st["playing"]:
            st["pos"] = min(st["pos"] + time.time() - st["at"], st["dur"] or 1e9)
        return st

    def act(self, name, value=None):
        async def go():
            s = self.session()             # the player on screen, not whatever Windows calls current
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

# ----------------------------------------------------------------- bring the playing app forward
user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM), W.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
user32.SetForegroundWindow.argtypes = [W.HWND]
user32.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
user32.IsIconic.argtypes = [W.HWND]
user32.IsWindowVisible.argtypes = [W.HWND]
user32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
user32.GetWindow.argtypes = [W.HWND, W.UINT]; user32.GetWindow.restype = W.HWND

def _exe_of(hwnd):
    pid = W.DWORD(); user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)       # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    buf, n = ctypes.create_unicode_buffer(520), W.DWORD(520)
    kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)); kernel32.CloseHandle(h)
    return os.path.splitext(os.path.basename(buf.value))[0].lower()

def open_app(aumid, title=""):
    """Bring the app that is playing to the front (restoring it if minimised); launch it if it has no window."""
    a = (aumid or "").lower()
    if not a:
        return
    alias = {"308046b0af4a39cb": "firefox", "msedge": "msedge"}
    wins = []
    def cb(h, _):
        if user32.IsWindowVisible(h) and not user32.GetWindow(h, 4):   # visible, not owned
            t = ctypes.create_unicode_buffer(300); user32.GetWindowTextW(h, t, 300)
            exe = _exe_of(h)
            if t.value and exe and (exe in a or alias.get(a.split("!")[0]) == exe):
                wins.append((title and title.lower() in t.value.lower(), h))
        return True
    user32.EnumWindows(ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)(cb), 0)
    if wins:
        h = sorted(wins, key=lambda w: not w[0])[0][1]               # prefer the window showing the song
        if user32.IsIconic(h):
            user32.ShowWindow(h, 9)
        user32.keybd_event(0x12, 0, 0, 0); user32.keybd_event(0x12, 0, 2, 0)   # lets a background app take focus
        user32.SetForegroundWindow(h)
    elif "spotify" in a:
        os.startfile("spotify:")                                      # also wakes Spotify from the tray
    elif "!" in aumid:
        os.startfile(f"shell:AppsFolder\\{aumid}")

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

def bare(title):
    """The song's name without versions and guests: 'Song - 2015 Remaster', 'Song (feat. X)', 'Song - Live'."""
    t = re.sub(r"\s*[\(\[][^\)\]]*(feat\.?|ft\.|with |remaster|version|edit|mix|live|mono|stereo)[^\)\]]*[\)\]]", "", title, flags=re.I)
    t = re.sub(r"\s+-\s+.*(remaster|version|edit|mix|live|mono|stereo|from ).*$", "", t, flags=re.I)
    return t.strip()

def fetch_lyrics(st):
    """[(seconds, line)] when synced lyrics exist, None when there are none, "offline" when lrclib couldn't be
    reached (that's not remembered: it's tried again)."""
    title, artist = tidy(st["title"], st["artist"])
    if not title:
        return None
    ua = {"User-Agent": "Espresso (github.com/Alrayyanumar56/espresso-mac-rice)"}
    def get(url):
        return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=10))
    first = artist.split(",")[0].split(" & ")[0].strip()
    cands, reached = [], False
    dur = round(st.get("dur") or 0)
    if st.get("album") and dur:                    # the exact record first (title, artist, album and length)
        try:
            r = get("https://lrclib.net/api/get?" + urllib.parse.urlencode(dict(track_name=title, artist_name=first,
                                                                                album_name=st["album"], duration=dur)))
            reached = True
            if r and r.get("syncedLyrics"):
                cands.append(r)
        except urllib.error.HTTPError:
            reached = True                          # 404: not that exact record
        except Exception:
            pass
    short = bare(title)
    for q in (dict(track_name=title, artist_name=first), dict(q=f"{first} {title}".strip()),
              dict(track_name=short, artist_name=first) if short != title else None):
        if not q:
            continue
        try:
            cands += get("https://lrclib.net/api/search?" + urllib.parse.urlencode(q))
            reached = True
        except Exception:
            pass
        if pick_synced(cands, st.get("dur") or 0):
            break
    if not reached:
        return "offline"
    return pick_synced(cands, st.get("dur") or 0)

def pick_synced(cands, dur):
    """The best timing among lrclib's versions of a song. Uploads differ (radio edits, video cuts) and some are
    simply mistimed, so: prefer versions whose length matches the player's, then the timing most of them agree
    on (when the first line starts), rather than trusting whichever single upload sorts first."""
    seen, opts = set(), []
    for r in cands:
        if not r.get("syncedLyrics") or r.get("id") in seen:
            continue
        seen.add(r.get("id"))
        L = lrc_lines(r["syncedLyrics"])
        sung = [t for t, w in L if w]
        if len(sung) >= 4:
            opts.append((abs((r.get("duration") or 0) - dur) if dur else 0, sung[0], L))
    if not opts:
        return None
    near = [o for o in opts if o[0] <= 2.5] or [o for o in opts if o[0] <= 6] or sorted(opts)[:3]
    votes = lambda o: sum(abs(p[1] - o[1]) < 0.8 for p in near)      # versions that start the words together
    return max(near, key=lambda o: (votes(o), -o[0]))[2]

def art_colors(raw):
    """Spotify-like card colours from the album art: its most vivid common colour, at a calm brightness."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw)).convert("RGB").resize((40, 40))
        best, score = (90, 60, 45), -1
        for count, (r, g, b) in im.getcolors(1600):
            h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
            sc = count * (0.25 + s) * (0.2 if l < 0.12 or l > 0.9 else 1)
            if sc > score:
                best, score = (r, g, b), sc
        h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in best))
        s = min(max(s, 0.22), 0.55)
        top = colorsys.hls_to_rgb(h, 0.42, s); bot = colorsys.hls_to_rgb(h, 0.33, s)
        f = lambda c: ",".join(str(round(x * 255)) for x in c)
        return f(top), f(bot)
    except Exception:
        return "88,62,46", "62,44,33"

class Lyrics:
    CFG = r"Espresso\Lyrics"
    SLOTS = 7          # L0..L6; which one is "current" depends on the style (see style())

    def __init__(self, media):
        self.m, self.key, self.lines, self.cache, self.shown, self.idx = media, None, None, {}, None, None
        self.skin = os.path.join(sys.modules["theme"].documents(), "Rainmeter", "Skins", "Espresso", "Lyrics", "Lyrics.ini")
        self.stamp, self.visible, self.art_key = None, None, None
        self.mode, self.cur = "float", 3
        self.nudge_file, self.nudge_db = os.path.join(NP_DIR, "nudge.ini"), os.path.join(NP_DIR, "nudges.json")
        try:
            self.nudges = json.load(open(self.nudge_db, encoding="utf-8"))
        except (OSError, ValueError):
            self.nudges = {}
        self.nudge_seen = None
        threading.Thread(target=self._run, daemon=True).start()

    def nudge(self):
        """Seconds the user shifted this song's lyrics by scrolling on them (kept per song)."""
        try:
            m = os.path.getmtime(self.nudge_file)
        except OSError:
            m = None
        if m != self.nudge_seen and self.key:
            self.nudge_seen = m
            try:
                raw = open(self.nudge_file, "rb").read()         # Rainmeter may rewrite it as UTF-16
                txt = raw.decode("utf-16") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "ignore")
                v = float(re.search(r"Nudge=(-?[\d.]+)", txt)[1])
            except (OSError, TypeError, ValueError):
                v = 0.0
            if abs(v - self.nudges.get(self.key, 0.0)) > 1e-6:
                self.nudges[self.key] = round(v, 2)
                if not v: self.nudges.pop(self.key, None)
                try: json.dump(self.nudges, open(self.nudge_db, "w", encoding="utf-8"))
                except OSError: pass
        return self.nudges.get(self.key, 0.0)

    def load_nudge(self):
        """New song: put its saved offset where the skin's scroll actions add to it."""
        v = self.nudges.get(self.key, 0.0)
        try:
            os.makedirs(NP_DIR, exist_ok=True)
            open(self.nudge_file, "w", encoding="utf-8").write(f"[Variables]\nNudge={v:g}\n")
            self.nudge_seen = os.path.getmtime(self.nudge_file)
        except OSError:
            pass
        self.send(Nudge=f"{v:g}")

    def send(self, **v):
        c = self.CFG
        # updated twice: line positions depend on the heights of their neighbours, which change with the text
        return bang("".join(f'[!SetVariable {k} "{clean(x)}" "{c}"]' for k, x in v.items()) +
                    f'[!UpdateMeter * "{c}"][!UpdateMeter * "{c}"][!Redraw "{c}"]')

    def style(self):
        """'card' (Spotify card: current line is slot 2) or 'float' (every other style: slot 3), read from the skin."""
        try:
            return "card" if "[Card]" in open(self.skin, encoding="utf-16", errors="ignore").read() else "float"
        except OSError:
            return "float"

    def show(self, on):
        if on != self.visible and bang(f'[!{"ShowFade" if on else "HideFade"} "{self.CFG}"]'):
            self.visible = on

    def place_once(self):
        """First run only: load the card in the right-hand column. Later the user's own position is kept."""
        ini = os.path.join(APPDATA, "Rainmeter", "Rainmeter.ini")
        try:
            if "[Espresso\\Lyrics]" in open(ini, encoding="utf-16", errors="ignore").read():
                return
        except OSError:
            return
        if os.path.exists(self.skin) and bang(f'[!ActivateConfig "{self.CFG}" "Lyrics.ini"]'):
            time.sleep(1.5)
            s = user32.GetDpiForSystem() / 96
            x = round(user32.GetSystemMetrics(0) / s) - 44 - 360
            bang(f'[!Move "{x}" "144" "{self.CFG}"][!ZPos "-2" "{self.CFG}"]')

    def _run(self):
        time.sleep(3)
        self.place_once()
        while True:
            if busy():
                time.sleep(1); continue
            try:
                self.tick()
            except Exception:
                pass
            time.sleep(0.1)

    def header(self, st):
        """Song, artist, art and card colour, once per track."""
        if self.art_key == st["key"]:
            return
        os.makedirs(NP_DIR, exist_ok=True)
        art, raw = "", self.m.art[2] if self.m.art[0] == st["key"] else None
        if raw:
            art = os.path.join(NP_DIR, "art-" + hashlib.md5(raw).hexdigest()[:10] + ".png")
            for old in glob.glob(os.path.join(NP_DIR, "art-*.png")):
                if old != art:
                    try: os.remove(old)
                    except OSError: pass
            if not os.path.exists(art):
                open(art, "wb").write(raw)
        self.art_path = art
        bg, bg2 = art_colors(raw) if raw else ("88,62,46", "62,44,33")
        title, artist = tidy(st["title"], st["artist"])
        if self.send(Title=title, Artist=artist, Art=art, Bg=bg, Bg2=bg2, Nudge=f"{self.nudges.get(st['key'], 0.0):g}") and self.m.art[0] == st["key"]:
            self.art_key = st["key"]           # art for this track has arrived (or it has none): done

    def tick(self):
        try:  # theme switches rebuild the skin, which wipes its variables: send everything again
            stamp = (os.path.getmtime(self.skin), user32.FindWindowW("DummyRainWClass", None))
        except OSError:
            stamp = None
        now = time.time()
        if stamp != self.stamp:
            self.stamp = stamp
            self.mode = self.style(); self.cur = 3 if self.mode == "float" else 2
            # Rainmeter refreshes a moment *after* the files change, wiping what we just sent: send again a few times
            self.resend = [now, now + 1.2, now + 2.5, now + 5, now + 9]
        if getattr(self, "resend", None) and now >= self.resend[0]:
            self.resend.pop(0)
            self.shown, self.art_key, self.visible = None, None, None
        st = self.m.now()
        if not st.get("active") or not st["title"]:
            self.key = None; return self.show(False)
        if st["key"] != self.key:
            self.key, self.idx = st["key"], None
            self.load_nudge()
            self.lines = self.cache.get(st["key"], "loading")
            if st["key"] not in self.cache:
                def load(k=st["key"], s=st):
                    for wait in (0, 5, 15, 40):        # offline (or lrclib busy): try again a few times
                        time.sleep(wait)
                        got = fetch_lyrics(s)
                        if got != "offline":
                            break
                    if got == "offline":
                        got = None; self.cache.pop(k, None)      # not remembered: tried again next time it plays
                    else:
                        self.cache[k] = got
                    if self.key == k: self.lines = got
                threading.Thread(target=load, daemon=True).start()
        self.header(st)
        self.show(True)
        L = self.lines
        if L == "loading" or not L:
            msg = "…" if L == "loading" else "Lyrics aren't available for this song"
            return self.slots([msg if n == self.cur else "" for n in range(self.SLOTS)], None)
        p = st["pos"] + LEAD + self.nudge()
        i = max((n for n, (t, _) in enumerate(L) if t <= p), default=-1)
        line = lambda n: (L[n][1] or "♪") if 0 <= n < len(L) else ""
        texts = [line(i - self.cur + n) for n in range(self.SLOTS)]
        if i < 0:
            texts[self.cur] = "♪"
        self.slots(texts, i)

    def slots(self, texts, idx):
        sig = (self.key, tuple(texts))
        if sig == self.shown:
            return
        step = idx is not None and self.idx is not None and idx == self.idx + 1
        c = self.CFG
        if self.mode == "float":
            # the new line starts one line lower and dim, then glides up and lights up (size never changes:
            # growing it made long lines re-wrap mid-glide)
            frames = [(36, None, 110), (25, None, 150), (16, None, 190), (9, None, 220), (4, None, 240), (1, None, 250), (0, None, 255)]
        else:
            frames = [(30, None, None), (22, None, None), (15, None, None), (10, None, None), (6, None, None), (3, None, None), (0, None, None)]
        first = frames[0] if step else frames[-1]
        extra = {"Shift": str(first[0])} | ({"CurA": str(first[2])} if first[2] else {})
        if self.send(**{f"L{n}": x for n, x in enumerate(texts)}, **extra):
            self.shown, self.idx = sig, idx
            if step:
                for sh, size, a in frames[1:]:
                    time.sleep(0.024)
                    v = f'[!SetVariable Shift "{sh}" "{c}"]' + (f'[!SetVariable CurA "{a}" "{c}"]' if a else "")
                    bang(v + f'[!UpdateMeter * "{c}"][!UpdateMeter * "{c}"][!Redraw "{c}"]')

def mmss(s):
    s = int(max(0, s)); return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"

class Music:
    """Feeds the Now Playing widget (Espresso/Music): song, artist, cover, progress, and carries out its buttons.
    A button click writes 'cmd|n' to cmd.ini (n counts up, so the same button twice still registers)."""
    CFG = r"Espresso\Music"

    def __init__(self, media, lyrics):
        self.m, self.ly, self.sent, self.cmd_seen = media, lyrics, None, None
        self.cmd_file = os.path.join(os.path.dirname(self.ly.skin), "..", "Music", "cmd.ini")
        self.stamp = None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        time.sleep(3)
        if os.path.isdir(os.path.dirname(self.cmd_file)) and not os.path.exists(self.cmd_file):
            open(self.cmd_file, "w", encoding="utf-16").write("[Variables]\nCmd=\n")   # the skin can only write to it if it exists
        try: self.cmd_seen = os.path.getmtime(self.cmd_file)
        except OSError: pass
        while True:
            if busy():
                time.sleep(1); continue
            try:
                self.tick()
            except Exception:
                pass
            time.sleep(0.25)

    def command(self):
        try:
            m = os.path.getmtime(self.cmd_file)
        except OSError:
            return
        if m == self.cmd_seen:
            return
        self.cmd_seen = m
        raw = open(self.cmd_file, "rb").read()
        txt = raw.decode("utf-16") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "ignore")
        c = re.search(r"Cmd=(\w+)(?::([\d.]+))?", txt)
        if not c:
            return
        if c[1] in ("toggle", "next", "prev"):
            self.m.act(c[1])
        elif c[1] == "seek" and c[2]:
            st = self.m.now()
            if st.get("can_seek"):
                self.m.act("seek", st["dur"] * min(100.0, float(c[2])) / 100)
        elif c[1] == "open":
            st = self.m.now()
            threading.Thread(target=open_app, args=(st.get("app"), st.get("title", "")), daemon=True).start()
        self.sent = None

    def tick(self):
        self.command()
        skin = os.path.join(os.path.dirname(self.ly.skin), "..", "Music", "Music.ini")
        try:   # a rebuilt skin starts with its defaults: send everything again
            stamp = (os.path.getmtime(skin), user32.FindWindowW("DummyRainWClass", None))
        except OSError:
            return
        if stamp != self.stamp:
            self.stamp, self.sent = stamp, None
            self.resend = [time.time() + d for d in (1.2, 2.5, 5)]
        if getattr(self, "resend", None) and time.time() >= self.resend[0]:
            self.resend.pop(0); self.sent = None
        st = self.m.now()
        if st.get("active") and st.get("title"):
            title, artist = tidy(st["title"], st["artist"])
            art = getattr(self.ly, "art_path", "") if self.ly.art_key == st["key"] else ""
            prog = f"{st['pos'] / st['dur']:.3f}" if st.get("dur") else "0"
            v = dict(Title=title, Artist=artist or " ", Art=art, Prog=prog, Glyph="\ue769" if st["playing"] else "\ue768",
                     Cur=mmss(st["pos"]) if st.get("dur") else " ", Dur=mmss(st["dur"]) if st.get("dur") else " ")
        else:
            v = dict(Title="Nothing playing", Artist="Play something and it shows up here", Art="", Prog="0", Glyph="\ue768",
                     Cur=" ", Dur=" ")
        if v == self.sent:
            return
        c = self.CFG
        if bang("".join(f'[!SetVariable {k} "{clean(x)}" "{c}"]' for k, x in v.items()) +
                f'[!SetOption ArtEmpty Hidden "{1 if v["Art"] else 0}" "{c}"][!UpdateMeter * "{c}"][!Redraw "{c}"]'):
            self.sent = v

# ----------------------------------------------------------------- real blur behind glass widgets
class Glass:
    """Rainmeter can't blur what's behind a skin, so this does it the way blur plugins do: Windows' own
    blur-behind on each glass widget's window, clipped to the panel's rounded corners. gen_rainmeter.py
    lists the skins that are one panel from corner to corner (@Resources/glass.json); the mode comes from
    Studio's Bar & dock page (bar.json: blur = off | blur | acrylic)."""
    def __init__(self, skins):
        self.skins, self.done = skins, {}
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:   # measure and clip in real pixels, whatever the scaling
            user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass
        time.sleep(4)
        while True:
            try:
                self.tick()
            except Exception:
                pass
            time.sleep(2)

    def mode(self):
        try:
            v = json.load(open(os.path.join(os.path.expanduser("~"), ".config", "espresso", "bar.json"), encoding="utf-8")).get("wblur", "off")
        except Exception:
            v = "off"
        return v if v in ("off", "blur", "acrylic") else "off"

    def tick(self):
        try:
            man = json.load(open(os.path.join(self.skins, "@Resources", "glass.json"), encoding="utf-8"))
        except Exception:
            man = {}
        mode, seen = self.mode(), set()
        @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)          # the prototype EnumWindows.argtypes was given
        def cb(h, _):
            c = ctypes.create_unicode_buffer(64); user32.GetClassNameW(h, c, 64)
            if c.value == "RainmeterMeterWindow":
                t = ctypes.create_unicode_buffer(400); user32.GetWindowTextW(h, t, 400)
                parts = t.value.replace("/", "\\").split("\\")
                if len(parts) >= 3 and parts[-3].lower() == "espresso" and parts[-2] in man:
                    seen.add(h); self.apply(h, man[parts[-2]], mode)
            return True
        user32.EnumWindows(cb, 0)
        self.done = {h: v for h, v in self.done.items() if h in seen}

    def apply(self, h, panel, mode):
        r = W.RECT(); user32.GetWindowRect(h, ctypes.byref(r))
        w, hh = r.right - r.left, r.bottom - r.top
        pw, ph, rad = panel
        sc = w / pw if pw else 1
        fits = abs(hh - ph * sc) <= max(3, 0.03 * hh)       # the window is just the panel (nothing sticks out)
        key = (w, hh, mode if fits else "off")
        if self.done.get(h) == key:
            return
        on = fits and mode != "off"
        if on:
            d = max(2, round(2 * rad * sc))
            user32.SetWindowRgn(h, ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, w + 1, hh + 1, d, d), True)
        else:
            user32.SetWindowRgn(h, None, True)
        class ACCENT(ctypes.Structure):
            _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int), ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]
        class WCAD(ctypes.Structure):
            _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]
        acc = ACCENT({"blur": 3, "acrylic": 4}.get(mode, 0) if on else 0, 2 if mode == "acrylic" else 0, 0x22100B09, 0)
        data = WCAD(19, ctypes.cast(ctypes.pointer(acc), ctypes.c_void_p), ctypes.sizeof(acc))
        user32.SetWindowCompositionAttribute(h, ctypes.byref(data))
        self.done[h] = key

# ----------------------------------------------------------------- dock watcher (UI Automation)
class Chip:
    """Watches Seelen UI's dock: where the music chip is (a wide button with a song title in it) and where every
    icon is (for the hover tick). Reading the dock costs CPU in both apps, so it only happens while the cursor is
    near the bottom of a dock window: a cheap check of one icon says whether the dock is out, and only then is
    the whole dock read again (at most twice a second)."""
    HOT = 110                       # logical px above the bottom of the dock window where the dock can be

    def __init__(self):
        import clr
        from System import IntPtr
        for asm in ("UIAutomationTypes", "UIAutomationClient"):   # WPF assemblies need their full name
            clr.AddReference(f"{asm}, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35")
        from System.Windows.Automation import AutomationElement as AE, TreeScope, PropertyCondition, ControlType
        self.AE, self.TS, self.PC, self.CT, self.Ptr = AE, TreeScope, PropertyCondition, ControlType, IntPtr
        self.chips = []          # [(rect, [button rects])]
        self.items = []          # icon rects, left to right (dock out only)
        self.docks, self.probe = [], {}      # [(hwnd, rect)], hwnd -> (a cached icon element, time of last full read)
        threading.Thread(target=self._run, daemon=True).start()

    def dock_windows(self):
        out = []
        @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)          # the prototype EnumWindows.argtypes was given
        def cb(h, _):
            t = ctypes.create_unicode_buffer(32); user32.GetWindowTextW(h, t, 32)
            if t.value == "Dock/Taskbar" and user32.IsWindowVisible(h):
                r = W.RECT(); user32.GetWindowRect(h, ctypes.byref(r)); out.append((h, (r.left, r.top, r.right, r.bottom)))
            return True
        user32.EnumWindows(cb, 0)
        return out

    def near(self, pt):
        for h, r in self.docks:
            hot = round(self.HOT * scale_at(pt))
            if inside(pt, (r[0], max(r[1], r[3] - hot), r[2], r[3])):
                return h
        return None

    def _run(self):
        listed = 0.0
        while True:
            pause = 0.15
            try:
                if time.time() - listed > 3:
                    self.docks, listed = self.dock_windows(), time.time()
                h = None if busy() else self.near(cursor())
                if h is None:
                    self.chips, self.items, pause = [], [], 0.2
                elif not self.out(h):
                    self.chips, self.items = [], []
                else:
                    el, when = self.probe.get(h, (None, 0))
                    if time.time() - when > 0.5:
                        self.chips, self.items = self.find(h)
                    pause = 0.1
            except Exception:
                self.chips, self.items, self.probe = [], [], {}
            time.sleep(pause)

    def out(self, h):
        """Is this dock showing? One property read on a remembered icon (a full read when there is none yet)."""
        el = self.probe.get(h, (None, 0))[0]
        if el is not None:
            try:
                return not el.Current.IsOffscreen
            except Exception:
                self.probe.pop(h, None)
        self.find(h)
        return self.probe.get(h, (None, 0))[0] is not None and bool(self.items)

    def find(self, h):
        AE, TS, PC, CT = self.AE, self.TS, self.PC, self.CT
        rect = lambda q: (int(q.X), int(q.Y), int(q.X + q.Width), int(q.Y + q.Height))
        chips, items, first = [], [], None
        d = AE.FromHandle(self.Ptr(int(h)))
        for b in d.FindAll(TS.Descendants, PC(AE.ControlTypeProperty, CT.Button)):
            first = first or b
            r = b.Current.BoundingRectangle
            if b.Current.IsOffscreen or r.Height < 16:          # hidden dock
                continue
            if r.Width >= r.Height * 2.2 and b.FindFirst(TS.Descendants, PC(AE.ControlTypeProperty, CT.Text)) is not None:
                inner = [x.Current.BoundingRectangle for x in b.FindAll(TS.Descendants, PC(AE.ControlTypeProperty, CT.Button))]
                chips.append((rect(r), [rect(q) for q in inner]))
            elif r.Width >= r.Height * 0.6 and rect(r) not in items:     # an icon (not a separator; no doubles)
                items.append(rect(r))
        self.probe[h] = (first, time.time())
        self.items = sorted(items)
        return chips, self.items

# ----------------------------------------------------------------- hover tick
TICK = os.path.join(NP_DIR, "tick-v1.wav")

def make_tick():
    """A soft, short 'tick' (synthesised once: a damped 2.6 kHz ping with a little click on top)."""
    if os.path.exists(TICK):
        return TICK
    import math, struct, wave, random
    rate, n = 44100, int(44100 * 0.035)
    rnd = random.Random(7)
    frames = []
    for i in range(n):
        t = i / rate
        v = math.sin(2 * math.pi * 2600 * t) * math.exp(-t * 190) * 0.55 + (rnd.random() * 2 - 1) * math.exp(-t * 900) * 0.25
        frames.append(struct.pack("<h", int(max(-1, min(1, v)) * 32767 * 0.32)))
    os.makedirs(NP_DIR, exist_ok=True)
    with wave.open(TICK + ".tmp", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(b"".join(frames))
    os.replace(TICK + ".tmp", TICK)
    return TICK

class Tick:
    """Plays the tick when the cursor moves onto another dock icon (Bar & dock page: 'Hover sound')."""
    def __init__(self, chip):
        self.chip, self.last, self.on, self.read = chip, None, True, 0.0
        try:
            make_tick()
        except Exception:
            self.on = False

    def update(self, pt):
        if time.time() - self.read > 2:
            self.read = time.time()
            self.on = bar_cfg().get("sound", True) is not False and os.path.exists(TICK)
        items = self.chip.items
        key = next((i for i, r in enumerate(items) if r[0] <= pt[0] < r[2] and r[1] - 12 <= pt[1] < r[3] + 6), None)
        if key is not None and key != self.last and self.on:
            import winsound
            winsound.PlaySound(TICK, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        self.last = key

# ----------------------------------------------------------------- dock card window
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

user32.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]

class Api:
    def __init__(self, media, popup=None):
        self._m, self._p = media, popup
    def state(self):
        return self._m.now()
    def art(self):
        return self._m.art[1]
    def toggle(self): self._m.act("toggle")
    def next(self): self._m.act("next")
    def prev(self): self._m.act("prev")
    def seek(self, sec): self._m.act("seek", sec)
    def open(self):
        st = self._m.now()
        if self._p: self._p.hide()
        open_app(st.get("app"), st.get("title", ""))
    def colors(self):
        th = sys.modules["theme"]
        key = th.read(th.STATE).strip() if os.path.exists(th.STATE) else "espresso"
        T = th.Tint(th.THEMES.get(key, th.THEMES["espresso"]))
        return {k: "#" + T.hex6(v) for k, v in dict(deep="120C09", accent="C8A27A", cream="EADBC8").items()}

class Popup:
    def __init__(self, media, chip):
        self.m, self.chip, self.win = media, chip, None
        self.hwnd, self.visible, self.rect = None, False, (0, 0, 0, 0)

    def show(self, chip_rect):
        if not self.hwnd:
            self.hwnd = user32.FindWindowW(None, TITLE)
            if self.hwnd:  # no taskbar button / Alt+Tab entry, rounded corners
                GWL_EXSTYLE = -20
                user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, (user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE) | 0x80) & ~0x40000)
                pref = ctypes.c_int(2)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(self.hwnd, 33, ctypes.byref(pref), 4)
                none = ctypes.c_uint(0xFFFFFFFE)        # DWMWA_BORDER_COLOR = none: no grey rim around the corners
                ctypes.windll.dwmapi.DwmSetWindowAttribute(self.hwnd, 34, ctypes.byref(none), 4)
        cx = (chip_rect[0] + chip_rect[2]) // 2
        s = scale_at((cx, chip_rect[1]))
        w, h = round(CARD_W * s), round(CARD_H * s)
        mon = monitor_rect((cx, chip_rect[1]))
        x = max(mon[0] + 8, min(cx - w // 2, mon[2] - w - 8))
        y = max(mon[1] + 8, chip_rect[1] - h - round(12 * s))
        self.rect = (x, y, x + w, y + h)
        self.topmost()
        if not self.visible:
            self.win.show()
            self.win.evaluate_js("window.opening && opening()")
        self.visible = True

    def topmost(self):
        """Stay above the dock's own tooltip (both are topmost; the last one raised wins)."""
        if self.hwnd:
            x, y, r, b = self.rect
            user32.SetWindowPos(self.hwnd, W.HWND(-1), x, y, r - x, b - y, 0x0010 | 0x0040)   # NOACTIVATE | SHOW

    def hide(self):
        if self.visible:
            self.win.hide()
            try:
                self.win.evaluate_js("window.closing && closing()")
            except Exception:
                pass
        self.visible = False

    def loop(self):
        hover_since, last_in, was_down, n = None, 0, False, 0
        tick = Tick(self.chip)
        top = False
        while True:
            # 60 checks a second while the dock is out or the cursor is on the top bar, 5 a second otherwise
            time.sleep(1 / 60 if (self.chip.items or self.visible or top) else 0.2)
            n += 1
            pt = cursor()
            tick.update(pt)
            down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
            pressed, was_down = down and not was_down, down
            dash = getattr(self, "dash", None)
            if dash:
                try:
                    top = dash.poll(pt, pressed)
                except Exception:
                    top = False
            side = getattr(self, "side", None)
            if side:
                try:
                    top = side.poll(pt) or top
                except Exception:
                    pass
            hit = next(((r, b) for r, b in self.chip.chips if inside(pt, r)), None)
            if self.visible and n % 15 == 0:
                self.topmost()
            if hit:
                rect, buttons = hit
                if pressed and not any(inside(pt, b) for b in buttons):   # click / tap the chip: open the player
                    self.hide()
                    st = self.m.now()
                    threading.Thread(target=open_app, args=(st.get("app"), st.get("title", "")), daemon=True).start()
                    hover_since = time.time() + 3            # don't pop the card straight back up
                    continue
                hover_since = hover_since or time.time()
                if not self.visible and time.time() - hover_since > 0.12:
                    self.show(rect)
                last_in = time.time()
                continue
            hover_since = None
            if not self.visible:
                continue
            x0, y0, x1, y1 = self.rect
            bridge = x0 <= pt[0] < x1 and y1 <= pt[1] < y1 + 60           # the gap between card and chip
            if inside(pt, self.rect, 4) or bridge:
                last_in = time.time()
            elif time.time() - last_in > 0.35 or pressed:
                self.hide()

HTML = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
:root{--deep:#120C09;--accent:#C8A27A;--cream:#EADBC8}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;overflow:hidden;background:var(--deep);color:#fff;font-family:"Segoe UI Variable Text","Segoe UI",sans-serif;
 user-select:none;-webkit-user-select:none}
#bg{position:absolute;inset:-40px;background:var(--deep) center/cover;filter:blur(34px) saturate(1.3);transform:scale(1.15);transition:background-image .4s}
#bg::after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgb(0 0 0/.38),rgb(0 0 0/.62))}
#wrap{position:relative;height:100%;padding:14px 16px 12px;display:grid;grid-template-columns:auto 1fr auto;grid-template-rows:1fr auto;
 column-gap:12px;row-gap:10px;transition:opacity .16s,transform .24s cubic-bezier(.16,1,.3,1)}
#wrap.in{opacity:0;transform:translateY(6px)}
#art{width:58px;height:58px;border-radius:9px;background:rgb(255 255 255/.08) center/cover;cursor:pointer;
 box-shadow:0 6px 16px -6px rgb(0 0 0/.7),inset 0 0 0 1px rgb(255 255 255/.10);transition:transform .15s}
#art:hover{transform:scale(1.04)}
#meta{min-width:0;align-self:center;cursor:pointer}
#title{font:600 14px "Segoe UI Variable Display","Segoe UI";white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#artist{font-size:12px;color:rgb(255 255 255/.66);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}
#meta:hover #title{text-decoration:underline;text-underline-offset:3px;text-decoration-color:rgb(255 255 255/.35)}
#ctl{display:flex;align-items:center;gap:2px;align-self:center}
button{all:unset;cursor:pointer;display:grid;place-items:center;width:32px;height:32px;border-radius:50%;color:#fff;transition:background .15s,transform .1s}
button:hover{background:rgb(255 255 255/.12)}button:active{transform:scale(.88)}
button:disabled{opacity:.3;pointer-events:none}
button.pp{width:36px;height:36px}
svg{width:16px;height:16px;fill:currentColor}button.pp svg{width:20px;height:20px}
#row{grid-column:1/-1;display:flex;align-items:center;gap:10px;font-size:10.5px;color:rgb(255 255 255/.6);font-variant-numeric:tabular-nums}
#row span{min-width:30px}#row span:last-child{text-align:right}
#bar{flex:1;position:relative;height:14px;cursor:pointer;touch-action:none}
#bar .t,#bar .f{position:absolute;left:0;top:5px;height:4px;border-radius:4px;transition:height .12s,top .12s}
#bar .t{right:0;background:rgb(255 255 255/.18)}#bar .f{background:#fff}
#bar .k{position:absolute;top:2px;width:10px;height:10px;margin-left:-5px;border-radius:50%;background:#fff;box-shadow:0 1px 4px rgb(0 0 0/.5);
 transform:scale(0);transition:transform .12s}
#bar:hover .k,#bar.drag .k{transform:scale(1)}#bar:hover .f,#bar.drag .f{background:var(--accent)}
#bar:hover .t,#bar:hover .f,#bar.drag .t,#bar.drag .f{top:4.5px;height:5px}
#bar.off{pointer-events:none;opacity:.45}
#empty{position:absolute;inset:0;display:none;place-items:center;color:rgb(255 255 255/.6);font-size:13px}
body.none #wrap{display:none}body.none #empty{display:grid}
</style></head><body>
<div id="bg"></div>
<div id="wrap" class="in">
 <div id="art" title="Open the player"></div>
 <div id="meta" title="Open the player"><div id="title">&nbsp;</div><div id="artist">&nbsp;</div></div>
 <div id="ctl">
  <button id="prev" title="Previous"><svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9.5 12z"/></svg></button>
  <button class="pp" id="pp" title="Play / pause"><svg viewBox="0 0 24 24"><path id="ppi" d="M7 4.5v15l13-7.5z"/></svg></button>
  <button id="next" title="Next"><svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l10.5-7z"/></svg></button>
 </div>
 <div id="row"><span id="cur">0:00</span><div id="bar"><div class="t"></div><div class="f"></div><div class="k"></div></div><span id="dur">0:00</span></div>
</div>
<div id="empty">Nothing is playing</div>
<script>
const $=s=>document.querySelector(s), PLAY="M7 4.5v15l13-7.5z", PAUSE="M6 4.5h4.2v15H6zM13.8 4.5H18v15h-4.2z";
let st={active:false}, t0=0, artKey=null, dragging=false, dragPos=0, api=null;
const fmt=s=>{s=Math.max(0,Math.floor(s||0));const h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=String(s%60).padStart(2,"0");return h?`${h}:${String(m).padStart(2,"0")}:${x}`:`${m}:${x}`};
function pos(){return dragging?dragPos:Math.min(st.dur||0,st.pos+(st.playing?(performance.now()-t0)/1000:0))}
let shown=true, drawing=false;
function draw(){
 if(!shown){drawing=false;return}
 if(st.active){const p=pos(),f=st.dur?p/st.dur*100:0;$(".f").style.width=f+"%";$(".k").style.left=f+"%";$("#cur").textContent=fmt(p)}
 requestAnimationFrame(draw)}
function startDraw(){if(!drawing){drawing=true;requestAnimationFrame(draw)}}
async function poll(){
 try{const s=await api.state();st=s;t0=performance.now();
  document.body.classList.toggle("none",!s.active);
  if(s.active){$("#title").textContent=s.title||"Unknown";$("#artist").textContent=s.artist||" ";
   $("#dur").textContent=s.dur?fmt(s.dur):"";$("#ppi").setAttribute("d",s.playing?PAUSE:PLAY);
   $("#bar").classList.toggle("off",!s.can_seek);$("#next").disabled=!s.can_next;$("#prev").disabled=!s.can_prev;
   if(s.key!==artKey){artKey=s.key;const a=await api.art(),u=a?`url("${a}")`:"none";$("#art").style.backgroundImage=u;$("#bg").style.backgroundImage=u}}
 }catch(e){}
 if(shown)setTimeout(poll,400)}
async function colors(){try{const c=await api.colors();for(const k in c)document.documentElement.style.setProperty("--"+k,c[k])}catch(e){}}
window.opening=()=>{api=api||(window.pywebview&&pywebview.api);if(!api)return;const was=shown;shown=true;colors();const w=$("#wrap");w.classList.add("in");setTimeout(()=>w.classList.remove("in"),30);startDraw();if(!was)poll()};
window.closing=()=>{shown=false};   // hidden: no animation frames, no polling (saves CPU all day)
const bar=$("#bar");
function at(e){const r=bar.getBoundingClientRect();return Math.max(0,Math.min(1,(e.clientX-r.left)/r.width))*(st.dur||0)}
bar.addEventListener("pointerdown",e=>{if(!st.can_seek)return;dragging=true;bar.classList.add("drag");bar.setPointerCapture(e.pointerId);dragPos=at(e)});
bar.addEventListener("pointermove",e=>{if(dragging)dragPos=at(e)});
bar.addEventListener("pointerup",async e=>{if(!dragging)return;dragPos=at(e);st.pos=dragPos;t0=performance.now();dragging=false;bar.classList.remove("drag");await api.seek(dragPos)});
$("#pp").onclick=async()=>{st.playing=!st.playing;st.pos=pos();t0=performance.now();$("#ppi").setAttribute("d",st.playing?PAUSE:PLAY);await api.toggle()};
$("#next").onclick=()=>api.next();$("#prev").onclick=()=>api.prev();
$("#art").onclick=$("#meta").onclick=()=>api.open();
window.addEventListener("pywebviewready",()=>{api=pywebview.api;colors();poll();startDraw();$("#wrap").classList.remove("in");shown=false});
</script></body></html>"""

def main():
    # Chromium stops drawing a page whose window it thinks is covered, and notices late when it's uncovered: the
    # dashboard would open as an empty box for half a second. Our pages sleep on their own when closed, so tell it not to.
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "") +
                                                           " --disable-features=CalculateNativeWinOcclusion"
                                                           " --disable-background-timer-throttling --disable-renderer-backgrounding"
                                                           " --disable-backgrounding-occluded-windows").strip()
    import webview
    def taskbar_check():            # Espresso's dock switched off: the Windows taskbar stays after sign-in
        for wait in (15, 30):
            time.sleep(wait)
            try:
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import bar; bar.ensure_taskbar()
            except Exception:
                pass
    threading.Thread(target=taskbar_check, daemon=True).start()
    media = Media()       # (Seelen's own "hide on overlap" hides the dock under full-screen apps: no guard needed)
    ly = Lyrics(media)
    Music(media, ly)
    Glass(os.path.dirname(os.path.dirname(ly.skin)))
    chip = Chip()
    pop = Popup(media, chip)
    pop.win = webview.create_window(TITLE, html=HTML, js_api=Api(media, pop), width=CARD_W, height=CARD_H, frameless=True,
                                    easy_drag=False, resizable=False, on_top=True, hidden=True, focus=False,
                                    background_color="#120C09", shadow=True)
    try:   # the dashboard that drops down from the top bar's clock (same browser engine: little extra memory)
        import dashboard
        pop.dash = dashboard.create(webview, media, ly, Api(media, pop))
    except Exception:
        pop.dash = None
    try:   # the Shell desktop style: frame, sidebar and panels that drop out of the frame (shown only when chosen)
        import shell
        sh = shell.Shell(busy)
        side = None
        try:   # the right-hand panel: volume and brightness, power, background apps
            import panel
            side = panel.Side(sh, busy)
            side.win = webview.create_window(panel.TITLE, html=panel.HTML, js_api=panel.PanelApi(side, pop.dash),
                                             width=panel.PW, height=panel.PH, min_size=(20, 100), frameless=True, easy_drag=False,
                                             resizable=False, on_top=True, hidden=True, focus=True, background_color="#FBF6F0", shadow=False)
            pop.side = side
        except Exception:
            side = None
        sh.sidebar = webview.create_window(shell.SIDEBAR_TITLE, html=shell.SIDEBAR_HTML, js_api=shell.SidebarApi(sh, pop.dash, media, side),
                                           width=shell.BAR_W, height=800, min_size=(20, 100), frameless=True, easy_drag=False, resizable=False,
                                           on_top=True, hidden=True, focus=False, background_color="#FBF6F0", shadow=False)
        if pop.dash:
            pop.dash.shell = sh
    except Exception:
        pass
    def begin():
        time.sleep(1.5)
        try:   # the dashboard lives shown-but-clipped-to-nothing (it opens instantly that way: see Dash.park)
            if pop.dash and not pop.dash.visible:
                d = pop.dash
                dashboard.keep_backdrop()      # before anything else can switch on Mica (see there)
                d.hwnd = d.hwnd or user32.FindWindowW(None, dashboard.TITLE)
                if d.hwnd:
                    d.win.show()           # shown once and parked off screen: it stays awake and opens instantly
                    d.park()
        except Exception:
            pass
        try:
            side = getattr(pop, "side", None)
            if side and side.find():
                side.win.show()
                side.park()
        except Exception:
            pass
        pop.loop()
    webview.start(begin, gui="edgechromium", private_mode=True)
