"""Generate the Espresso Rainmeter suite from a shelves.json config.

Usage: python gen_rainmeter.py shelves.json [--force-ini]

shelves.json:
{
  "name": "Sam",                      # greeting name; "" hides the name
  "screen_width": 2560,               # primary monitor width in physical pixels
  "groups": [
    {"title": "Games", "items": [{"label": "Steam", "path": "C:\\...\\Steam.lnk", "icon": "Steam.png"}]},
    ...
  ]
}
Icons are read from <skins>/Espresso/@Resources/icons (see extract-icons.ps1).
Groups fill the shorter column unless they set "side": "left"/"right";
the System card does the same ("system_side"). Optional "scale" overrides the DPI scale.
"""
import json, os, sys, ctypes
from ctypes import wintypes

def _documents():
    buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)  # CSIDL_PERSONAL (honours OneDrive redirect)
    return buf.value or os.path.expandvars(r"%USERPROFILE%\Documents")

def _dpi_scale():
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return ctypes.windll.user32.GetDpiForSystem() / 96.0
    except Exception:
        return 1.0

SKINS = os.environ.get("ESPRESSO_SKINS") or os.path.join(_documents(), "Rainmeter", "Skins", "Espresso")
INI = os.environ.get("ESPRESSO_INI") or os.path.expandvars(r"%APPDATA%\Rainmeter\Rainmeter.ini")
COLS, CELL_W, CELL_H, PAD, HEAD, ICON = 5, 100, 104, 22, 58, 60
CARD_W = COLS * CELL_W + PAD * 2

VARIABLES = """[Variables]
Cream=234,219,200
CreamHi=255,246,234
Latte=200,162,122
Muted=160,136,118
Font=Segoe UI Variable Display
FontText=Segoe UI Variable Text
GlassStroke=255,240,220,34
"""

def header(name):
    return f"""[Rainmeter]
Update=1000
AccurateText=1
ContextTitle=Espresso {name}

[Metadata]
Name=Espresso {name}
Author=Alrayyan Umar
Information=Coffee liquid-glass desktop suite (espresso-mac-rice)

@Include=#@#Variables.inc
"""

def card_bg(w, h, r=20):
    return f"""[Bg]
Meter=Shape
Shape=Rectangle 0.5,0.5,{w-1},{h-1},{r} | Fill LinearGradient GlassGrad | StrokeWidth 1 | Stroke Color #GlassStroke#
GlassGrad=90 | 255,244,228,34 ; 0.0 | 34,23,17,150 ; 0.28 | 24,16,12,170 ; 1.0
Shape2=Line {r},1.5,{w-r},1.5 | StrokeWidth 1 | Stroke Color 255,250,242,70
Shape3=Rectangle 0,{h-26},{w},26,{r} | Fill LinearGradient Lip | StrokeWidth 0
Lip=90 | 0,0,0,0 ; 0.0 | 200,162,122,14 ; 1.0
"""

def title_block(title, count=None):
    s = f"""[Title]
Meter=String
Text={title}
X={PAD + 6}
Y=20
FontFace=#Font#
FontWeight=600
FontSize=13
FontColor=#Cream#
AntiAlias=1
"""
    if count is not None:
        s += f"""
[Count]
Meter=String
Text={count}
X=8R
Y=24
FontFace=#FontText#
FontSize=10
FontColor=#Muted#
AntiAlias=1
"""
    return s

def shelf(title, items):
    rows = (len(items) + COLS - 1) // COLS
    h = HEAD + rows * CELL_H + 12
    out = [header(title), card_bg(CARD_W, h), title_block(title, len(items))]
    for i, it in enumerate(items):
        cx, cy = PAD + (i % COLS) * CELL_W, HEAD + (i // COLS) * CELL_H
        ix, iy = cx + (CELL_W - ICON) // 2, cy + 4
        hov = (f"[!ShowMeter H{i}][!SetOption I{i} X {ix-4}][!SetOption I{i} Y {iy-5}]"
               f"[!SetOption I{i} W {ICON+8}][!SetOption I{i} H {ICON+8}][!SetOption L{i} FontColor #CreamHi#]"
               f"[!UpdateMeter H{i}][!UpdateMeter I{i}][!UpdateMeter L{i}][!Redraw]")
        leave = (f"[!HideMeter H{i}][!SetOption I{i} X {ix}][!SetOption I{i} Y {iy}]"
                 f"[!SetOption I{i} W {ICON}][!SetOption I{i} H {ICON}][!SetOption L{i} FontColor #Cream#,200]"
                 f"[!UpdateMeter H{i}][!UpdateMeter I{i}][!UpdateMeter L{i}][!Redraw]")
        out.append(f"""[H{i}]
Meter=Shape
Shape=Rectangle {cx+6},{cy-2},{CELL_W-12},{CELL_H-4},16 | Fill LinearGradient HG{i} | StrokeWidth 1 | Stroke Color 255,240,220,40
HG{i}=90 | 255,244,228,40 ; 0.0 | 200,162,122,26 ; 1.0
Hidden=1

[I{i}]
Meter=Image
ImageName=#@#icons\\{it['icon']}
X={ix}
Y={iy}
W={ICON}
H={ICON}
PreserveAspectRatio=1
AntiAlias=1
ToolTipText={it['label']}
MouseOverAction={hov}
MouseLeaveAction={leave}
LeftMouseUpAction=["{it['path']}"]

[L{i}]
Meter=String
Text={it['label']}
X={cx + CELL_W // 2}
Y={cy + ICON + 12}
W={CELL_W - 8}
StringAlign=Center
ClipString=1
FontFace=#FontText#
FontSize=9
FontColor=#Cream#,200
AntiAlias=1
""")
    return "\n".join(out), h

def clock(name):
    who = f", {name}" if name else ""
    greet = lambda g: f'[!SetOption Greet Text "{g}{who}"][!UpdateMeter Greet][!Redraw]'
    return header("Clock") + f"""
[mTime]
Measure=Time
Format=%#I:%M

[mDate]
Measure=Time
Format=%A, %B %#d

[mHour]
Measure=Time
Format=%H
IfCondition=(mHour < 5) || (mHour >= 21)
IfTrueAction={greet("Good night")}
IfCondition2=(mHour >= 5) && (mHour < 12)
IfTrueAction2={greet("Good morning")}
IfCondition3=(mHour >= 12) && (mHour < 17)
IfTrueAction3={greet("Good afternoon")}
IfCondition4=(mHour >= 17) && (mHour < 21)
IfTrueAction4={greet("Good evening")}

[Date]
Meter=String
MeasureName=mDate
X=450
Y=0
W=900
StringAlign=Center
FontFace=#Font#
FontWeight=500
FontSize=20
FontColor=#Cream#,225
AntiAlias=1
InlineSetting=Shadow | 0 | 1 | 6 | 0,0,0,110

[Time]
Meter=String
MeasureName=mTime
X=450
Y=-6R
W=900
StringAlign=Center
FontFace=#Font#
FontWeight=250
FontSize=118
FontColor=#CreamHi#
AntiAlias=1
InlineSetting=GradientColor | 90 | 255,248,238,255 ; 0.0 | 222,194,160,255 ; 1.0
InlineSetting2=Shadow | 0 | 3 | 18 | 0,0,0,120

[Greet]
Meter=String
Text=Hello{who}
X=450
Y=-10R
W=900
StringAlign=Center
FontFace=#Font#
FontSize=13
FontColor=#Latte#,230
AntiAlias=1
InlineSetting=Shadow | 0 | 1 | 6 | 0,0,0,110
"""

def system():
    w = CARD_W - PAD * 2
    def bar(i, label, m, y):
        return f"""[Lbl{i}]
Meter=String
Text={label}
X={PAD + 2}
Y={y}
FontFace=#FontText#
FontWeight=600
FontSize=10
FontColor=#Muted#
AntiAlias=1

[Val{i}]
Meter=String
MeasureName={m}
Text=%1%
Percentual=1
NumOfDecimals=0
X={CARD_W - PAD - 2}
Y={y}
StringAlign=Right
FontFace=#FontText#
FontWeight=600
FontSize=10
FontColor=#Cream#
AntiAlias=1

[Bar{i}]
Meter=Shape
X={PAD}
Y={y + 22}
DynamicVariables=1
Shape=Rectangle 0,0,{w},6,3 | Fill Color 255,240,220,22 | StrokeWidth 0
Shape2=Rectangle 0,0,(Clamp([{m}:%],2,100)*{w}/100),6,3 | Fill LinearGradient BG{i} | StrokeWidth 0
BG{i}=0 | 164,123,85,255 ; 0.0 | 230,203,168,255 ; 1.0
"""
    return "\n".join([header("System"), card_bg(CARD_W, 196), """[mCPU]
Measure=CPU

[mRAM]
Measure=PhysicalMemory

[mGPU]
Measure=Plugin
Plugin=UsageMonitor
Alias=GPU
Index=1
MaxValue=100

[mGPUv]
Measure=Calc
Formula=Clamp(mGPU,0,100)
MinValue=0
MaxValue=100
""", title_block("System"), bar(0, "CPU", "mCPU", 60), bar(1, "MEMORY", "mRAM", 98), bar(2, "GPU", "mGPUv", 136)]), 196

def lyrics(w=1000):
    """Synced lyrics, driven by `Espresso.exe --media` (it sets Song/Prev/Cur/Next with bangs)."""
    line = lambda name, y, size, color, weight=400: f"""[{name}]
Meter=String
Text=#{name}#
DynamicVariables=1
X={w // 2}
Y={y}
W={w - 40}
StringAlign=Center
ClipString=1
FontFace=#Font#
FontWeight={weight}
FontSize={size}
FontColor={color}
StringEffect=Shadow
FontEffectColor=0,0,0,150
AntiAlias=1
"""
    return header("Lyrics").replace("Update=1000", "Update=-1") + f"""
[Variables]
Song=
Prev=
Cur=
Next=

[Hit]
Meter=Image
W={w}
H=176
SolidColor=0,0,0,1

""" + line("Song", 0, 11, "#Latte#", 600) + line("Prev", 34, 15, "#Cream#,120") +         line("Cur", 64, 28, "#CreamHi#", 600) + line("Next", 122, 15, "#Cream#,120")

def write(rel, text):
    p = os.path.join(SKINS, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-16") as f:  # UTF-16 so Rainmeter reads non-ASCII names
        f.write(text)

def main():
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    force = "--force-ini" in sys.argv
    sw, M, TOP, GAP = int(cfg.get("screen_width", 2560)), 56, 110, 24
    # Rainmeter scales skins AND positions by the system DPI, so lay out in its
    # scaled units: logical screen width = physical width / scale.
    sc = float(cfg.get("scale") or _dpi_scale())
    sw = round(sw / sc)
    cw = CARD_W
    write("@Resources/Variables.inc", VARIABLES)
    write("Clock/Clock.ini", clock(cfg.get("name", "")))
    write("Lyrics/Lyrics.ini", lyrics(max(480, min(1000, sw - 2 * (M + cw + GAP)))))  # fits between the side panels
    cols = {"L": TOP, "R": TOP}
    layout = {"Espresso\\Clock": dict(WindowX="50%", WindowY="96", AnchorX="50%"),
              "Espresso\\Lyrics": dict(WindowX="50%", WindowY="64%", AnchorX="50%")}
    for n, g in enumerate(cfg["groups"]):
        for it in g["items"]:
            if not os.path.exists(os.path.join(SKINS, "@Resources", "icons", it["icon"])):
                print("warning: missing icon", it["icon"])
        folder = "".join(ch for ch in g["title"] if ch.isalnum()) or f"Group{n}"
        txt, h = shelf(g["title"], g["items"])
        write(f"{folder}/{folder}.ini", txt)
        side = (g.get("side") or ("L" if cols["L"] <= cols["R"] else "R")).upper()[0]
        x = M if side == "L" else sw - M - cw
        layout[f"Espresso\\{folder}"] = dict(WindowX=str(x), WindowY=str(cols[side]))
        cols[side] += h + GAP
    txt, h = system()
    write("System/System.ini", txt)
    side = (cfg.get("system_side") or ("L" if cols["L"] <= cols["R"] else "R")).upper()[0]
    layout["Espresso\\System"] = dict(WindowX=str(M if side == "L" else sw - M - cw), WindowY=str(cols[side]))

    if os.path.exists(INI) and not force:
        print("Rainmeter.ini exists; load the skins from Rainmeter Manage, or rerun with --force-ini")
    else:
        lines = ["[Rainmeter]", "Logging=0", "DisableVersionCheck=1", ""]
        for sec, pos in layout.items():
            lines += [f"[{sec}]", "Active=1", "AlwaysOnTop=-2", "Draggable=1", "SnapEdges=1", "KeepOnScreen=1", "SavePosition=1"]
            lines += [f"{k}={v}" for k, v in pos.items()] + [""]
        os.makedirs(os.path.dirname(INI), exist_ok=True)
        open(INI, "w", encoding="utf-16").write("\n".join(lines))
        print("wrote", INI)
    for k, v in layout.items():
        print(k, v)

if __name__ == "__main__":
    main()
