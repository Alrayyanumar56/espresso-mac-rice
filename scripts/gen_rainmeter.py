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

# ---- layout (logical px; Rainmeter scales by DPI) -------------------------------------------------
# A calm two-column desktop: clock + compact app shelves on the left, system strip + lyrics on the
# right, nothing in the middle so the wallpaper breathes.
M, TOP, GAP = 44, 64, 14                         # screen margin, below the top bar, gap between cards
COLS, CELL, ICON, PAD, HEAD = 6, 52, 34, 14, 36  # compact shelves: 6 icons a row, no labels
CARD_W = COLS * CELL + PAD * 2                   # 340
RIGHT_W = 360                                    # system strip + lyrics card

VARIABLES = """[Variables]
Cream=234,219,200
CreamHi=255,246,234
Latte=200,162,122
Muted=160,136,118
Font=Segoe UI Variable Display
FontText=Segoe UI Variable Text
GlassStroke=255,240,220,26
"""

def header(name, update=1000):
    return f"""[Rainmeter]
Update={update}
AccurateText=1
ContextTitle=Espresso {name}

[Metadata]
Name=Espresso {name}
Author=Alrayyan Umar
Information=Coffee liquid-glass desktop suite (espresso-mac-rice)

@Include=#@#Variables.inc
"""

def card_bg(w, h, r=16):
    """Quiet glass: one soft fill, a hairline border and a faint top highlight."""
    return f"""[Bg]
Meter=Shape
Shape=Rectangle 0.5,0.5,{w-1},{h-1},{r} | Fill LinearGradient GlassGrad | StrokeWidth 1 | Stroke Color #GlassStroke#
GlassGrad=90 | 255,244,228,18 ; 0.0 | 26,18,14,120 ; 0.35 | 20,14,11,135 ; 1.0
Shape2=Line {r},1.5,{w-r},1.5 | StrokeWidth 1 | Stroke Color 255,250,242,40
"""

def caption(name, text, x, y, size=9, color="#Muted#", extra=""):
    return f"""[{name}]
Meter=String
Text={text}
X={x}
Y={y}
FontFace=#FontText#
FontWeight=600
FontSize={size}
FontColor={color}
StringCase=Upper
InlineSetting=CharacterSpacing | 1.2
AntiAlias=1
{extra}"""

def shelf(title, items):
    rows = (len(items) + COLS - 1) // COLS
    h = HEAD + rows * CELL + PAD - 6
    out = [header(title), card_bg(CARD_W, h),
           caption("Title", title, PAD + 2, 13, extra="DynamicVariables=1\n"),
           caption("Count", str(len(items)), CARD_W - PAD - 2, 13, color="#Muted#,150", extra="StringAlign=Right\n")]
    for i, it in enumerate(items):
        cx, cy = PAD + (i % COLS) * CELL, HEAD - 4 + (i // COLS) * CELL
        ix, iy = cx + (CELL - ICON) // 2, cy + (CELL - ICON) // 2
        label = it["label"].replace('"', "'")
        hov = (f"[!ShowMeter H{i}][!SetOption I{i} X {ix-2}][!SetOption I{i} Y {iy-2}][!SetOption I{i} W {ICON+4}][!SetOption I{i} H {ICON+4}]"
               f'[!SetOption Title Text "{label}"][!SetOption Title FontColor #CreamHi#]'
               f"[!UpdateMeter H{i}][!UpdateMeter I{i}][!UpdateMeter Title][!Redraw]")
        leave = (f"[!HideMeter H{i}][!SetOption I{i} X {ix}][!SetOption I{i} Y {iy}][!SetOption I{i} W {ICON}][!SetOption I{i} H {ICON}]"
                 f'[!SetOption Title Text "{title}"][!SetOption Title FontColor #Muted#]'
                 f"[!UpdateMeter H{i}][!UpdateMeter I{i}][!UpdateMeter Title][!Redraw]")
        out.append(f"""[H{i}]
Meter=Shape
Shape=Rectangle {cx+3},{cy+3},{CELL-6},{CELL-6},12 | Fill Color 255,240,220,22 | StrokeWidth 1 | Stroke Color 255,240,220,30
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
MouseOverAction={hov}
MouseLeaveAction={leave}
LeftMouseUpAction=["{it['path']}"]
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

{caption("Greet", "Hello" + who, 4, 0, 9, "#Latte#", "InlineSetting2=Shadow | 0 | 1 | 4 | 0,0,0,90\n")}
[Time]
Meter=String
MeasureName=mTime
X=0
Y=6R
FontFace=#Font#
FontWeight=200
FontSize=58
FontColor=#CreamHi#
AntiAlias=1
InlineSetting=Shadow | 0 | 2 | 12 | 0,0,0,100

[Date]
Meter=String
MeasureName=mDate
X=4
Y=-4R
FontFace=#Font#
FontWeight=400
FontSize=13
FontColor=#Cream#,200
AntiAlias=1
InlineSetting=Shadow | 0 | 1 | 4 | 0,0,0,90
"""

def system():
    """One slim strip: three columns, each a label, a value and a hairline bar."""
    w, h = RIGHT_W, 66
    col = (w - PAD * 2 - 24) // 3
    out = [header("System"), card_bg(w, h), """[mCPU]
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
"""]
    for i, (label, m) in enumerate((("CPU", "mCPU"), ("RAM", "mRAM"), ("GPU", "mGPUv"))):
        x = PAD + i * (col + 12)
        out.append(caption(f"L{i}", label, x, 13, 8) + f"""
[V{i}]
Meter=String
MeasureName={m}
Text=%1%
Percentual=1
NumOfDecimals=0
X={x + col}
Y=11
StringAlign=Right
FontFace=#FontText#
FontWeight=600
FontSize=10
FontColor=#Cream#
AntiAlias=1

[B{i}]
Meter=Shape
X={x}
Y=40
DynamicVariables=1
Shape=Rectangle 0,0,{col},3,1.5 | Fill Color 255,240,220,26 | StrokeWidth 0
Shape2=Rectangle 0,0,(Clamp([{m}:%],3,100)*{col}/100),3,1.5 | Fill Color #Latte# | StrokeWidth 0
""")
    return "\n".join(out), h

HEADER_CARD = """[ArtMask]
Meter=Shape
X=18
Y=18
Shape=Rectangle 0,0,44,44,8 | Fill Color 255,255,255,255 | StrokeWidth 0

[Art]
Meter=Image
ImageName=#Art#
DynamicVariables=1
Container=ArtMask
W=44
H=44
PreserveAspectRatio=2

[Title]
Meter=String
Text=#Title#
DynamicVariables=1
X=74
Y=20
W=@W96@
ClipString=1
FontFace=#Font#
FontWeight=700
FontSize=12
FontColor=255,255,255,255
AntiAlias=1

[Artist]
Meter=String
Text=#Artist#
DynamicVariables=1
X=74
Y=2R
W=@W96@
ClipString=1
FontFace=#FontText#
FontSize=10
FontColor=255,255,255,170
AntiAlias=1

"""

def lyrics_card(w=RIGHT_W, h=440, header_on=True):
    """'Card' style: Spotify's lyrics view. `Espresso.exe --media` fills it: the card colour comes from the
    album art, sung lines are dim white, the current line white, upcoming lines dark; it scrolls as you listen."""
    top = 78 if header_on else 14              # lyrics start below the header
    lines = []
    for n in range(7):
        y = f"({top + 14}+#Shift#)" if n == 0 else "14R"
        lines.append(f"""[L{n}]
Meter=String
Text=#L{n}#
DynamicVariables=1
Container=Clip
X=22
Y={y}
W={w - 44}
ClipString=2
FontFace=#Font#
FontWeight=700
FontSize=17
FontColor=#C{n}#
AntiAlias=1
""")
    return header("Lyrics", -1) + f"""
[Variables]
Bg=58,40,30
Bg2=30,21,16
Title=
Artist=
Art=
Shift=0
L0=
L1=
L2=
L3=
L4=
L5=
L6=
C0=255,255,255,120
C1=255,255,255,150
C2=255,255,255,255
C3=0,0,0,190
C4=0,0,0,190
C5=0,0,0,190
C6=0,0,0,190

[Card]
Meter=Shape
DynamicVariables=1
Shape=Rectangle 0,0,{w},{h},18 | Fill LinearGradient G | StrokeWidth 0
G=90 | #Bg#,255 ; 0.0 | #Bg2#,255 ; 1.0
Shape2=Rectangle 0.5,0.5,{w-1},{h-1},18 | Fill Color 0,0,0,0 | StrokeWidth 1 | Stroke Color 255,255,255,26

""" + (HEADER_CARD.replace("@W96@", str(w - 96)) if header_on else "") + """
[Clip]
Meter=Shape
Shape=Rectangle 0,{top},{w},{h - top - 14},0 | Fill LinearGradient Fade | StrokeWidth 0
Fade=90 | 255,255,255,0 ; 0.0 | 255,255,255,255 ; 0.06 | 255,255,255,255 ; 0.82 | 255,255,255,0 ; 1.0

""" + "\n".join(lines)

def lyrics_float(w=RIGHT_W, h=420, header_on=True):
    """'Floating' style (default): no background, the current line large and centred, two-three lines
    above and below that fade out at the edges, gliding up as the song plays."""
    top = 34 if header_on else 0
    mid = top + (h - top) // 2 - 22                  # where the current line sits
    gap = 12
    shadow = "StringEffect=Shadow\nFontEffectColor=0,0,0,140\n"
    def line(n, y, size, color, weight):
        return f"""[L{n}]
Meter=String
Text=#L{n}#
DynamicVariables=1
Container=Clip
X=0
Y={y}
W={w}
ClipString=2
FontFace=#Font#
FontWeight={weight}
FontSize={size}
FontColor={color}
{shadow}AntiAlias=1
"""
    dim = "255,255,255,120"
    above = lambda n: f"([L{n + 1}:Y]-[L{n}:H]-{gap})"
    below = lambda n: f"([L{n - 1}:Y]+[L{n - 1}:H]+{gap})"
    meters = [line(3, f"({mid}+#Shift#)", "#CurSize#", "255,255,255,#CurA#", 800)]
    meters += [line(n, above(n), 15, dim, 600) for n in (2, 1, 0)]
    meters += [line(n, below(n), 15, dim, 600) for n in (4, 5, 6)]
    head = f"""[Song]
Meter=String
Text=#Title#  ·  #Artist#
DynamicVariables=1
X=0
Y=0
W={w}
ClipString=1
FontFace=#FontText#
FontWeight=700
FontSize=9
FontColor=#Latte#
StringCase=Upper
InlineSetting=CharacterSpacing | 1.2
InlineSetting2=Color | #Cream#,150
InlinePattern2=·.*$
{shadow}AntiAlias=1

""" if header_on else ""
    return header("Lyrics", -1) + f"""
[Variables]
Title=
Artist=
Art=
Bg=0,0,0
Bg2=0,0,0
Shift=0
CurSize=21
CurA=255
L0=
L1=
L2=
L3=
L4=
L5=
L6=

[Hit]
Meter=Image
W={w}
H={h}
SolidColor=0,0,0,1

{head}[Clip]
Meter=Shape
Shape=Rectangle 0,{top},{w},{h - top},0 | Fill LinearGradient Fade | StrokeWidth 0
Fade=90 | 255,255,255,0 ; 0.0 | 255,255,255,255 ; 0.26 | 255,255,255,255 ; 0.72 | 255,255,255,0 ; 1.0

""" + "\n".join(meters)

def widget_settings():
    p = os.path.join(os.path.expanduser("~"), ".config", "espresso", "widgets.json")
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def lyrics():
    ly = widget_settings().get("lyrics", {})
    on = ly.get("header", True)
    return lyrics_card(header_on=on) if ly.get("style") == "card" else lyrics_float(header_on=on)

def write(rel, text):
    p = os.path.join(SKINS, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-16") as f:  # UTF-16 so Rainmeter reads non-ASCII names
        f.write(text)

LAYOUT_VERSION = "2"   # bump when positions change, so existing installs get the new layout once

def main():
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    force = "--force-ini" in sys.argv
    sw = int(cfg.get("screen_width", 2560))
    # Rainmeter scales skins AND positions by the system DPI, so lay out in its
    # scaled units: logical screen width = physical width / scale.
    sc = float(cfg.get("scale") or _dpi_scale())
    sw = round(sw / sc)
    write("@Resources/Variables.inc", VARIABLES)
    write("Clock/Clock.ini", clock(cfg.get("name", "")))
    layout = {"Espresso\\Clock": dict(WindowX=str(M), WindowY=str(TOP))}
    y = TOP + 150                                  # shelves start under the clock
    for n, g in enumerate(cfg["groups"]):
        for it in g["items"]:
            if not os.path.exists(os.path.join(SKINS, "@Resources", "icons", it["icon"])):
                print("warning: missing icon", it["icon"])
        folder = "".join(ch for ch in g["title"] if ch.isalnum()) or f"Group{n}"
        txt, h = shelf(g["title"], g["items"])
        write(f"{folder}/{folder}.ini", txt)
        layout[f"Espresso\\{folder}"] = dict(WindowX=str(M), WindowY=str(y))
        y += h + GAP
    txt, h = system()
    write("System/System.ini", txt)
    rx = sw - M - RIGHT_W
    layout["Espresso\\System"] = dict(WindowX=str(rx), WindowY=str(TOP))
    write("Lyrics/Lyrics.ini", lyrics())
    layout["Espresso\\Lyrics"] = dict(WindowX=str(rx), WindowY=str(TOP + h + GAP))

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
