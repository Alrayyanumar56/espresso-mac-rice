"""Espresso Shell's right-hand panel: rest the mouse on the frame's right edge (or change the volume) and it slides
out of the frame. Vertical volume and brightness sliders, the power buttons, notifications, and the apps running in
the background (the ones behind the tray icons) with a Quit button each.

It's a browser window like the dashboard, parked off screen while closed (so it opens instantly and can never leave
a box behind), and it moves out of the frame one step per screen refresh with layered pieces rounding its corners.
"""
import ctypes, ctypes.wintypes as W, json, os, subprocess, sys, threading, time

import shell
import sysctl

TITLE = "Espresso Panel"
PW, PH = 268, 468                    # logical px
user32, gdi32, dwm = shell.user32, shell.gdi32, shell.dwm


class Side:
    def __init__(self, sh, busy):
        self.sh, self.busy = sh, busy
        self.win, self.hwnd = None, None
        self.visible, self.by_hover, self.hidden_at, self.shown_at = False, False, 0.0, 0.0
        self.lock = threading.RLock()
        self.pieces = []
        self.view = "controls"
        self.vol = None                              # last volume seen (for the on-screen display)
        self.vol_at = 0.0
        self.osd_until = 0.0
        self._edge_since = self._left_since = None
        self._mons, self._mons_at = [], 0.0

    # --------------------------------------------------------------- geometry
    def mon_at(self, pt):
        now = time.time()
        if now - self._mons_at > 2:
            self._mons, self._mons_at = shell.monitors(), now
        return next((m for m in self._mons if m[0][0] <= pt[0] < m[0][2] and m[0][1] <= pt[1] < m[0][3]), None)

    def rect(self, mon):
        s = mon[3]
        il, it, ir, ib = shell.inner(mon)
        w, h = round(PW * s), round(PH * s)
        return ir, it + (ib - it - h) // 2, w, h          # (right edge it grows from, top, width, height)

    # --------------------------------------------------------------- window
    def find(self):
        if not self.hwnd:
            self.hwnd = user32.FindWindowW(None, TITLE)
            if self.hwnd:
                ex = user32.GetWindowLongW(self.hwnd, -20)
                user32.SetWindowLongW(self.hwnd, -20, (ex | 0x80) & ~0x40000)        # no taskbar button, no Alt+Tab
        return self.hwnd

    def style(self):
        h = self.find()
        m = (ctypes.c_int * 4)(0, 0, 0, 0)
        dwm.DwmExtendFrameIntoClientArea(h, ctypes.byref(m))
        for attr, val in ((20, 0), (33, 1), (34, 0xFFFFFFFE), (38, 1)):          # light, square, no rim, no backdrop
            v = ctypes.c_uint(val); dwm.DwmSetWindowAttribute(h, attr, ctypes.byref(v), 4)

    def park(self):
        h = self.find()
        if not h:
            return
        user32.SetWindowRgn(h, None, True)
        self.style()
        vx = user32.GetSystemMetrics(76)
        user32.SetWindowPos(h, None, vx - 6000, -6000, 0, 0, 0x0001 | 0x0004 | 0x0010)
        self.parked = True

    def js(self, code):
        try:
            self.win.evaluate_js(code)
        except Exception:
            pass

    # --------------------------------------------------------------- pieces (rounded corners, joins)
    def _make_pieces(self):
        if len(self.pieces) == 4:
            return
        def mk():
            for n in ("tl", "bl", "jt", "jb"):
                self.pieces.append(shell.layered_window(f"Espresso Panel {n}"))
        self.sh.call(mk)

    def _paint_pieces(self, r, col):
        if getattr(self, "_drawn", None) == (r, col):
            return
        self._drawn = (r, col)
        tl, bl, jt, jb = self.pieces
        shell.paint(tl, shell.aa_disc(r, col, "tl"), -9000, -9000)
        shell.paint(bl, shell.aa_disc(r, col, "bl"), -9000, -9000)
        shell.paint(jt, shell.fillet(r, col, "br"), -9000, -9000)       # above the panel: frame on the right
        shell.paint(jb, shell.fillet(r, col, "tr"), -9000, -9000)       # below it

    def slide(self, opening, mon, dur=None):
        """Move the panel out of (or back into) the frame's right edge, one step per screen refresh."""
        dur = dur or (0.42 if opening else 0.26)
        X, y, w, h = self.rect(mon)
        s = mon[3]
        r = round(shell.RADIUS * s)
        pal = self.sh.pal or shell.palette()
        self._make_pieces(); self._paint_pieces(r, pal["paper"])
        tl, bl, jt, jb = self.pieces
        MOVE, NOSZ = 0x0010 | 0x0004, 0x0001
        user32.SetWindowPos(jt, None, X - r, y - r, 0, 0, MOVE | NOSZ)
        user32.SetWindowPos(jb, None, X - r, y + h, 0, 0, MOVE | NOSZ)
        for p in self.pieces:
            user32.SetWindowPos(p, W.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
        hwnd = self.find()
        def region(vis):
            rg = gdi32.CreateRectRgn(0, 0, max(1, vis), h)
            if vis > r:
                for y0 in (0, h - r):
                    n = gdi32.CreateRectRgn(0, y0, r, y0 + r)
                    gdi32.CombineRgn(rg, rg, n, 4); gdi32.DeleteObject(n)
            return rg
        corners = None
        def place(vis):
            nonlocal corners
            user32.SetWindowRgn(hwnd, region(vis), False)
            user32.SetWindowPos(hwnd, W.HWND(-1), X - vis, y, w, h, 0x0010)
            show = vis > r
            if show:
                user32.SetWindowPos(tl, None, X - vis, y, 0, 0, MOVE | NOSZ)
                user32.SetWindowPos(bl, None, X - vis, y + h - r, 0, 0, MOVE | NOSZ)
            if show != corners:
                corners = show
                for p in (tl, bl):
                    user32.ShowWindow(p, 8 if show else 0)
        if opening:
            for p in (jt, jb):
                user32.ShowWindow(p, 8)
        old_switch = sys.getswitchinterval(); sys.setswitchinterval(0.0005)
        th = shell.kernel32.GetCurrentThread(); old = shell.kernel32.GetThreadPriority(th)
        shell.kernel32.SetThreadPriority(th, 2)
        ease = shell.EMPHASIZED_IN if opening else shell.EMPHASIZED_OUT
        t0 = time.perf_counter()
        try:
            while True:
                k = min(1.0, (time.perf_counter() - t0) / dur)
                e = ease(k) if opening else 1 - ease(k)
                place(max(1, round(w * e)))
                if k >= 1:
                    break
                dwm.DwmFlush()
        finally:
            shell.kernel32.SetThreadPriority(th, old); sys.setswitchinterval(old_switch)
        if not opening:
            for p in self.pieces:
                user32.ShowWindow(p, 0)

    # --------------------------------------------------------------- open / close
    def show(self, view="controls", by_hover=False, osd=False):
        with self.lock:
            if self.visible:
                if view != self.view:
                    self.view = view
                    self.js(f"go({json.dumps(view)})")
                return
            if not self.find() or not self.sh.on:
                return
            pt = W.POINT(); user32.GetCursorPos(ctypes.byref(pt))
            mon = self.mon_at((pt.x, pt.y)) or next((m for m in shell.monitors() if m[2]), None)
            if not mon:
                return
            self.visible, self.by_hover, self.view, self.mon = True, by_hover, view, mon
            self.shown_at, self._left_since = time.time(), None
            self.osd_until = time.time() + 1.8 if osd else 0.0
            self.parked = False
            self.style()
            self.js(f"window.opening && opening({json.dumps(view)})")
            if not osd and not by_hover:
                user32.SetForegroundWindow(self.find())
            self.slide(True, mon)

    def hide(self):
        with self.lock:
            if not self.visible:
                return
            self.visible = False
            self.js("window.closing && closing()")
            try:
                self.slide(False, self.mon)
            finally:
                self.park()
                self.hidden_at = time.time()

    def toggle(self, view="controls"):
        if self.visible and self.view == view:
            threading.Thread(target=self.hide, daemon=True).start()
        else:
            threading.Thread(target=self.show, args=(view,), daemon=True).start()

    # --------------------------------------------------------------- the cursor loop (media helper, up to 60/s)
    def poll(self, pt):
        """Returns True while the cursor is near the right edge (the loop then checks faster)."""
        if not self.sh.on or self.busy():
            if self.visible:
                threading.Thread(target=self.hide, daemon=True).start()
            return False
        now = time.time()
        if not self.visible and now - self.hidden_at > 1 and now - getattr(self, "_guard", 0) > 1:
            self._guard = now                   # closed means parked off screen: put it back if anything moved it
            h = self.find()
            if h:
                r = W.RECT(); user32.GetWindowRect(h, ctypes.byref(r))
                if user32.IsIconic(h):                          # minimised by "show desktop"
                    user32.ShowWindow(h, 4); self.park()
                elif not user32.IsWindowVisible(h):
                    self.win.show(); self.park()
                elif r.right > user32.GetSystemMetrics(76) and r.bottom > user32.GetSystemMetrics(77):
                    self.park()
        if now - self.vol_at > 0.3:                                   # volume keys: show the sliders for a moment
            self.vol_at = now
            try:
                v = sysctl.volume()
                key = (v["level"], v["muted"])
                if self.vol is not None and key != self.vol and not self.visible and now - self.hidden_at > 0.5:
                    threading.Thread(target=self.show, kwargs={"osd": True}, daemon=True).start()
                elif self.visible:
                    self.js(f"window.vol && vol({v['level']}, {str(v['muted']).lower()})")
                    if self.osd_until:
                        self.osd_until = max(self.osd_until, now + 1.2) if key != self.vol else self.osd_until
                self.vol = key
            except Exception:
                pass
        mon = self.mon_at(pt)
        if not mon:
            return False
        X, y, w, h = self.rect(mon)
        s = mon[3]
        if not self.visible:
            if pt[0] >= X - 1 and y <= pt[1] < y + h:
                self._edge_since = self._edge_since or now
                if now - self._edge_since > 0.1 and now - self.hidden_at > 0.4:
                    self._edge_since = None
                    threading.Thread(target=self.show, kwargs={"by_hover": True}, daemon=True).start()
            else:
                self._edge_since = None
            return pt[0] >= X - round(60 * s)
        pad = round(12 * s)
        inside = pt[0] >= X - w - pad and y - pad <= pt[1] < y + h + pad
        if self.osd_until and inside and now - self.shown_at > 0.15:
            self.osd_until, self.by_hover = 0.0, True              # the pointer came over: it's a normal panel now
        if self.osd_until:
            if now > self.osd_until:
                self.osd_until = 0.0
                threading.Thread(target=self.hide, daemon=True).start()
        elif self.by_hover:
            if inside:
                self._left_since = None
            else:
                self._left_since = self._left_since or now
                if now - self._left_since > 0.35:
                    self._left_since = None
                    threading.Thread(target=self.hide, daemon=True).start()
        return True


class PanelApi:
    def __init__(self, side, dash=None):
        self._s, self._d = side, dash
    def colors(self):
        p = self._s.sh.pal or shell.palette()
        return {k: shell.hexc(v) for k, v in p.items() if isinstance(v, tuple)}
    def hide(self):
        if not self._s.by_hover and not self._s.osd_until:
            threading.Thread(target=self._s.hide, daemon=True).start()
    def state(self):
        b = sysctl.brightness()
        v = sysctl.volume()
        return {"volume": v["level"], "muted": v["muted"], "brightness": b,
                "night": sysctl.night_light(), "bt": sysctl.bluetooth()}
    def set_volume(self, v):
        sysctl.set_volume(v)
    def mute(self):
        v = sysctl.volume(); sysctl.set_volume(muted=not v["muted"])
    def set_brightness(self, v):
        sysctl.set_brightness(v)
    def apps(self):
        return [dict(a, icon=shell.icon_url(a["path"], 32)) for a in sysctl.background_apps()]
    def quit(self, exe):
        threading.Thread(target=sysctl.quit_app, args=(exe,), daemon=True).start()
    def notifications(self):
        threading.Thread(target=self._s.hide, daemon=True).start()
        shell.keys(0x5B, 0x4E)                                   # Win+N (Windows' notification centre)
    def action(self, what):
        threading.Thread(target=self._s.hide, daemon=True).start()
        if what == "lock":
            user32.LockWorkStation()
        elif what == "sleep":
            time.sleep(0.5); ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
        elif what in ("restart", "shutdown", "signout"):
            flag = {"restart": "/r", "shutdown": "/s", "signout": "/l"}[what]
            subprocess.Popen(["shutdown", flag] + ([] if what == "signout" else ["/t", "0"]), creationflags=0x08000000)


HTML = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
:root{--paper:#FBF6F0;--card:#F1E6DA;--card2:#E9DACA;--ink:#1A120E;--dim:#8A7A70;--accent:#7A5238;--accent2:#A47B55;--hi:#F6EDE2;
 --emph:cubic-bezier(.2,0,0,1);--tone:color-mix(in srgb,var(--accent) 16%,var(--paper));--tone2:color-mix(in srgb,var(--accent) 26%,var(--paper))}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;overflow:hidden;background:var(--paper);color:var(--ink);font-family:"Segoe UI Variable Text","Segoe UI",sans-serif;
 user-select:none;-webkit-user-select:none}
#root{height:100%;display:flex;flex-direction:column;padding:16px 16px 16px 18px}
#tabs{display:flex;gap:6px;align-items:center;margin-bottom:14px}
#tabs button.t{flex:1;height:34px;border-radius:17px;font:600 12.5px "Segoe UI Variable Text";color:var(--dim);transition:background .25s var(--emph),color .25s}
#tabs button.t.on{background:var(--tone2);color:var(--ink)}
button{all:unset;cursor:pointer;display:grid;place-items:center;transition:background .2s var(--emph),transform .15s var(--emph),border-radius .3s var(--emph)}
button:active{transform:scale(.92)}
svg{width:20px;height:20px;stroke:currentColor;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
#bell{width:34px;height:34px;border-radius:17px;color:var(--ink)}#bell:hover{background:var(--card)}
.view{flex:1;min-height:0;display:none}.view.on{display:flex;animation:in .38s var(--emph)}
@keyframes in{from{opacity:0;transform:translateX(14px)}to{opacity:1;transform:none}}
/* controls: two tall sliders and the power column */
#controls{gap:14px}
.sl{width:58px;display:flex;flex-direction:column;align-items:center;gap:8px}
.track{position:relative;flex:1;width:58px;border-radius:29px;background:var(--tone);overflow:hidden;cursor:pointer;touch-action:none}
.fill{position:absolute;left:0;right:0;bottom:0;border-radius:29px;background:var(--accent);min-height:58px;transition:height .18s var(--emph)}
.track.drag .fill{transition:none}
.knob{position:absolute;left:5px;right:5px;height:48px;border-radius:24px;background:var(--paper);display:grid;place-items:center;color:var(--accent);
 transition:bottom .18s var(--emph);box-shadow:0 2px 8px -2px rgb(0 0 0/.25)}
.track.drag .knob{transition:none}
.knob span{font:700 13px "Segoe UI Variable Display";font-variant-numeric:tabular-nums}
.sl small{font:600 11px "Segoe UI Variable Text";color:var(--dim)}
.sl.muted .fill{background:var(--dim)}
.sl.off{display:none}
#power{margin-left:auto;display:flex;flex-direction:column;gap:10px;align-items:center}
#power button{width:64px;height:58px;border-radius:20px;background:var(--tone);color:var(--ink)}
#power button:hover{background:var(--tone2);border-radius:26px}
#power button.sure{background:#C9533F;color:#fff;border-radius:29px}
#cat{width:64px;height:58px;display:grid;place-items:center}
#cat svg{width:62px;height:46px;stroke:none}
/* background apps */
#apps{flex-direction:column;gap:6px;overflow-y:auto;scrollbar-width:none}
#apps .row{display:flex;align-items:center;gap:10px;padding:8px 8px 8px 10px;border-radius:16px;background:var(--card);animation:in .3s var(--emph) both}
#apps img{width:24px;height:24px}
#apps b{flex:1;min-width:0;font:600 13px "Segoe UI Variable Text";white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#apps button{height:30px;padding:0 12px;border-radius:15px;background:var(--tone2);font:600 12px "Segoe UI Variable Text"}
#apps button:hover{background:#C9533F;color:#fff}
#apps .row.bye{opacity:.35;pointer-events:none}
#apps p{color:var(--dim);font-size:13px;text-align:center;margin:auto}
</style></head><body><div id="root">
 <div id="tabs"><button class="t on" data-v="controls">Controls</button><button class="t" data-v="apps">Background</button>
  <button id="bell" title="Notifications"><svg viewBox="0 0 24 24"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/></svg></button></div>
 <div class="view on" id="controls">
  <div class="sl" id="vol"><div class="track"><div class="fill"></div><div class="knob"><span>0</span></div></div><small id="volname">Volume</small></div>
  <div class="sl off" id="bri"><div class="track"><div class="fill"></div><div class="knob"><span>0</span></div></div><small>Screen</small></div>
  <div id="power">
   <button data-a="lock" title="Lock"><svg viewBox="0 0 24 24"><rect x="5" y="11" width="14" height="10" rx="3"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg></button>
   <button data-a="signout" title="Sign out (click twice)"><svg viewBox="0 0 24 24"><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 17l-5-5 5-5M5 12h11"/></svg></button>
   <div id="cat"><svg viewBox="0 0 120 86"><path d="M28 82c-2-14 6-26 32-26s34 12 32 26z" fill="#fff" stroke="var(--ink)" stroke-width="2.6"/>
    <path d="M30 60c-4-12-2-26 4-34l-1-14 12 9c5-2 10-2 15-2s10 0 15 2l12-9-1 14c6 8 8 22 4 34-6 6-18 9-30 9s-24-3-30-9z" fill="#fff" stroke="var(--ink)" stroke-width="2.6"/>
    <path d="M44 44q4-4 8 0M68 44q4-4 8 0" stroke="var(--ink)" stroke-width="2.6" fill="none" stroke-linecap="round"/>
    <path d="M57 51q3 3 6 0" stroke="var(--ink)" stroke-width="2.2" fill="none" stroke-linecap="round"/>
    <ellipse cx="41" cy="52" rx="4.5" ry="2.6" fill="#F4A6A6" opacity=".7"/><ellipse cx="79" cy="52" rx="4.5" ry="2.6" fill="#F4A6A6" opacity=".7"/></svg></div>
   <button data-a="sleep" title="Sleep"><svg viewBox="0 0 24 24"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg></button>
   <button data-a="restart" title="Restart (click twice)"><svg viewBox="0 0 24 24"><path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 4v5h-5"/></svg></button>
   <button data-a="shutdown" title="Shut down (click twice)"><svg viewBox="0 0 24 24"><path d="M12 3v9"/><path d="M6.3 6.3a8 8 0 1 0 11.4 0"/></svg></button>
  </div>
 </div>
 <div class="view" id="apps"></div>
</div><script>
const $=s=>document.querySelector(s);let api=null,shown=false,timer=0,view="controls";
async function colors(){try{const c=await api.colors();for(const k in c)document.documentElement.style.setProperty("--"+k,c[k])}catch(e){}}
function setSl(el,v,label){const t=el.querySelector(".track"),H=t.clientHeight,k=48,p=Math.max(0,Math.min(100,v));
 const y=5+(H-k-10)*p/100;el.querySelector(".knob").style.bottom=y+"px";el.querySelector(".fill").style.height=(y+k+5)+"px";el.querySelector(".knob span").textContent=label??Math.round(p)}
let dragV=null,dragB=null;
window.vol=(v,m)=>{if(dragV!==null)return;const e=$("#vol");e.classList.toggle("muted",m);setSl(e,v,m?"✕":null)};
function bri(v){const e=$("#bri");if(v===-1){e.classList.add("off");return}e.classList.remove("off");if(v!==null&&dragB===null)setSl(e,v)}
async function refresh(){try{const s=await api.state();vol(s.volume,s.muted);bri(s.brightness)}catch(e){}}
function slider(el,set,onDrag){const t=el.querySelector(".track");
 const at=e=>{const r=t.getBoundingClientRect();return Math.max(0,Math.min(100,(r.bottom-24-e.clientY)/(r.height-48)*100))};
 let last=0;t.addEventListener("pointerdown",e=>{t.setPointerCapture(e.pointerId);t.classList.add("drag");const v=at(e);onDrag(v);setSl(el,v);set(v)});
 t.addEventListener("pointermove",e=>{if(!t.classList.contains("drag"))return;const v=at(e);onDrag(v);setSl(el,v);const n=performance.now();if(n-last>40){last=n;set(v)}});
 t.addEventListener("pointerup",e=>{if(!t.classList.contains("drag"))return;const v=at(e);t.classList.remove("drag");set(v);setSl(el,v);onDrag(null)});
 t.addEventListener("wheel",e=>{const cur=parseFloat(el.querySelector(".knob span").textContent)||0;const v=Math.max(0,Math.min(100,cur+(e.deltaY<0?2:-2)));setSl(el,v);set(v)},{passive:true})}
slider($("#vol"),v=>api.set_volume(Math.round(v)),v=>dragV=v);slider($("#bri"),v=>api.set_brightness(Math.round(v)),v=>dragB=v);
$("#vol .knob").addEventListener("dblclick",()=>api.mute());
function go(v){view=v;document.querySelectorAll(".t").forEach(b=>b.classList.toggle("on",b.dataset.v===v));
 document.querySelectorAll(".view").forEach(x=>x.classList.toggle("on",x.id===v));if(v==="apps")apps()}
document.querySelectorAll(".t").forEach(b=>b.onclick=()=>go(b.dataset.v));
$("#bell").onclick=()=>api.notifications();
const sure={};document.querySelectorAll("[data-a]").forEach(b=>b.onclick=()=>{const a=b.dataset.a;
 if(["restart","shutdown","signout"].includes(a)&&!sure[a]){sure[a]=1;b.classList.add("sure");setTimeout(()=>{sure[a]=0;b.classList.remove("sure")},3000);return}
 api.action(a)});
async function apps(){const box=$("#apps");try{const a=await api.apps();
 if(!a.length){box.innerHTML="<p>Nothing running in the background</p>";return}
 box.replaceChildren(...a.map((x,i)=>{const r=document.createElement("div");r.className="row";r.style.animationDelay=i*25+"ms";
  r.innerHTML=(x.icon?`<img src="${x.icon}">`:"<span style='width:24px'></span>")+`<b></b><button>Quit</button>`;r.querySelector("b").textContent=x.name;
  r.querySelector("button").onclick=()=>{r.classList.add("bye");api.quit(x.id);setTimeout(apps,2600)};return r}))}catch(e){}}
window.opening=v=>{api=api||(window.pywebview&&pywebview.api);if(!api)return;shown=true;colors();go(v||"controls");refresh();clearInterval(timer);timer=setInterval(refresh,1500)};
window.closing=()=>{shown=false;clearInterval(timer)};
window.addEventListener("blur",()=>{if(shown&&api)api.hide()});
window.addEventListener("keydown",e=>{if(e.key==="Escape"&&api)api.hide()});
window.addEventListener("pywebviewready",()=>{api=pywebview.api;colors();refresh()});
</script></body></html>"""
