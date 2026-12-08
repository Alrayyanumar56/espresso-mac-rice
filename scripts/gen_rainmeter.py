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
import json, os, re, sys, ctypes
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

def _bar_cfg():
    try:
        return json.load(open(os.path.join(os.path.expanduser("~"), ".config", "espresso", "bar.json"), encoding="utf-8"))
    except Exception:
        return {}

# How see-through the glass body is. With real blur behind it (the media helper adds it) it can be much clearer.
GLASS_ALPHA = {"clear": (70, 95), "balanced": (120, 140), "dark": (175, 195)}[
    _bar_cfg().get("glass", "balanced") if _bar_cfg().get("glass") in ("clear", "balanced", "dark") else "balanced"]

def liquid(w, h, r):
    """iOS 26-style liquid glass: a clear body, a specular rim that catches light top-left and bottom-right,
    a soft inner glow along the top edge and a faint sheen over the upper half."""
    a1, a2 = GLASS_ALPHA
    return f"""Shape=Rectangle 0.5,0.5,{w - 1},{h - 1},{r} | Fill LinearGradient Body | StrokeWidth 1.3 | Stroke LinearGradient Rim
Body=90 | 255,248,238,30 ; 0.0 | 28,20,16,{a1} ; 0.42 | 20,14,11,{a2} ; 1.0
Rim=125 | 255,255,255,150 ; 0.0 | 255,250,240,46 ; 0.22 | 255,250,240,10 ; 0.55 | 255,250,240,26 ; 0.8 | 255,255,255,95 ; 1.0
Shape2=Rectangle 2,2,{w - 4},{h - 4},{max(2, r - 2)} | Fill Color 0,0,0,0 | StrokeWidth 1 | Stroke LinearGradient Inner
Inner=90 | 255,255,255,46 ; 0.0 | 255,255,255,0 ; 0.18 | 255,255,255,0 ; 0.85 | 255,255,255,14 ; 1.0
"""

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
X=0
Y=0
{liquid(w, h, r)}"""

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

def shelf(title, items, cols=COLS):
    COLS_ = cols
    card_w = COLS_ * CELL + PAD * 2
    rows = (len(items) + COLS_ - 1) // COLS_
    h = HEAD + rows * CELL + PAD - 6
    out = [header(title), card_bg(card_w, h),
           caption("Title", title, PAD + 2, 13, extra="DynamicVariables=1\n"),
           caption("Count", str(len(items)), card_w - PAD - 2, 13, color="#Muted#,150", extra="StringAlign=Right\n")]
    for i, it in enumerate(items):
        cx, cy = PAD + (i % COLS_) * CELL, HEAD - 4 + (i // COLS_) * CELL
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

NUDGE_INI = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Espresso", "nowplaying", "nudge.ini")

def nudge():
    """Scroll on the lyrics to fix a song that's out of sync: up = lyrics earlier, down = later (0.25 s a notch).
    Espresso.exe --media reads the file and remembers the offset for that song."""
    step = lambda d: f"[!SetVariable Nudge (#Nudge#{d}0.25)][!WriteKeyValue Variables Nudge (#Nudge#{d}0.25) \"{NUDGE_INI}\"]"
    return (f"MouseScrollUpAction={step('+')}\nMouseScrollDownAction={step('-')}\n"
            "ToolTipText=Out of sync? Scroll up if the words come late, down if they come early\n")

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
Nudge=0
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
""" + nudge() + f"""

""" + (HEADER_CARD.replace("@W96@", str(w - 96)) if header_on else "") + f"""
[Clip]
Meter=Shape
Shape=Rectangle 0,{top},{w},{h - top - 14},0 | Fill LinearGradient Fade | StrokeWidth 0
Fade=90 | 255,255,255,0 ; 0.0 | 255,255,255,255 ; 0.06 | 255,255,255,255 ; 0.82 | 255,255,255,0 ; 1.0

""" + "\n".join(lines)

def lyrics_float(w=RIGHT_W, h=420, header_on=True, center=False, scale=1.0, right=False):
    """'Floating' style (default): no background, the current line large and centred, two-three lines
    above and below that fade out at the edges, gliding up as the song plays."""
    top = 34 if header_on else 0
    mid = top + (h - top) // 2 - 22                  # where the current line sits
    gap = 12
    shadow = "StringEffect=Shadow\nFontEffectColor=0,0,0,140\n"
    align = f"X={w // 2}\nStringAlign=Center" if center else (f"X={w}\nStringAlign=Right" if right else "X=0")
    def line(n, y, size, color, weight):
        return f"""[L{n}]
Meter=String
Text=#L{n}#
DynamicVariables=1
Container=Clip
{align}
Y={y}
W={w}
ClipString=2
FontFace=#Font#
FontWeight={weight}
FontSize={size}
FontColor={color}
{shadow}AntiAlias=1
"""
    # every line has the same size and weight, so a line wraps the same way before, while and after it is
    # sung (growing the current line made long lines re-wrap mid-animation and split in two); the current
    # line stands out by brightness alone, like Apple Music
    dim = "255,255,255,92"
    above = lambda n: f"([L{n + 1}:Y]-[L{n}:H]-{gap})"
    below = lambda n: f"([L{n - 1}:Y]+[L{n - 1}:H]+{gap})"
    size = round(18 * scale)
    meters = [line(3, f"({mid}+#Shift#)", size, "255,255,255,#CurA#", 700)]
    meters += [line(n, above(n), size, dim, 700) for n in (2, 1, 0)]
    meters += [line(n, below(n), size, dim, 700) for n in (4, 5, 6)]
    head = f"""[Song]
Meter=String
Text=#Title#  ·  #Artist#
DynamicVariables=1
{align if right else "X=0"}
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
Nudge=0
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
""" + nudge() + f"""

{head}[Clip]
Meter=Shape
Shape=Rectangle 0,{top},{w},{h - top},0 | Fill LinearGradient Fade | StrokeWidth 0
Fade=90 | 255,255,255,0 ; 0.0 | 255,255,255,255 ; 0.26 | 255,255,255,255 ; 0.72 | 255,255,255,0 ; 1.0

""" + "\n".join(meters)


# ---- more widget versions -------------------------------------------------------------------------
def _greet_measure(who):
    greet = lambda g: f'[!SetOption Greet Text "{g}{who}"][!UpdateMeter Greet][!Redraw]'
    return f"""[mHour]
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
"""

def clock_hero(name, w=900):
    """Huge, thin, centred time with the date and greeting underneath."""
    who = f", {name}" if name else ""
    c = w // 2
    return header("Clock") + f"""
[mTime]
Measure=Time
Format=%#I:%M

[mDate]
Measure=Time
Format=%A, %B %#d

{_greet_measure(who)}
[Time]
Meter=String
MeasureName=mTime
X={c}
Y=0
StringAlign=Center
FontFace=#Font#
FontWeight=100
FontSize=112
FontColor=#CreamHi#
AntiAlias=1
InlineSetting=Shadow | 0 | 3 | 16 | 0,0,0,110

[Date]
Meter=String
MeasureName=mDate
X={c}
Y=-14R
StringAlign=Center
FontFace=#Font#
FontWeight=400
FontSize=16
FontColor=#Cream#,215
AntiAlias=1
InlineSetting=Shadow | 0 | 1 | 6 | 0,0,0,100

{caption("Greet", "Hello" + who, c, "10R", 9, "#Latte#", "StringAlign=Center\nInlineSetting2=Shadow | 0 | 1 | 4 | 0,0,0,90\n")}"""

def clock_stack(name):
    """Hours over minutes, big and bold, with the weekday on the side."""
    return header("Clock") + f"""
[mH]
Measure=Time
Format=%I

[mM]
Measure=Time
Format=%M

[mDay]
Measure=Time
Format=%A

[mDate]
Measure=Time
Format=%B %#d

[H]
Meter=String
MeasureName=mH
X=0
Y=0
FontFace=#Font#
FontWeight=800
FontSize=72
FontColor=#CreamHi#
AntiAlias=1
InlineSetting=Shadow | 0 | 2 | 12 | 0,0,0,110

[Mn]
Meter=String
MeasureName=mM
X=0
Y=-22R
FontFace=#Font#
FontWeight=800
FontSize=72
FontColor=#Latte#
AntiAlias=1
InlineSetting=Shadow | 0 | 2 | 12 | 0,0,0,110

{caption("Day", "[mDay]", 158, 30, 10, "#Cream#", "DynamicVariables=1\nInlineSetting2=Shadow | 0 | 1 | 4 | 0,0,0,90\n")}
[Date]
Meter=String
MeasureName=mDate
X=158
Y=4R
FontFace=#FontText#
FontSize=11
FontColor=#Cream#,170
AntiAlias=1
"""

def clock_line(name):
    """One quiet line: weekday, date and time."""
    return header("Clock") + _box(420, 24) + """
[mLine]
Measure=Time
Format=%A, %B %#d   %#I:%M %p

[Line]
Meter=String
MeasureName=mLine
X=0
Y=0
FontFace=#FontText#
FontWeight=600
FontSize=11
FontColor=#Cream#,230
AntiAlias=1
InlineSetting=Shadow | 0 | 1 | 5 | 0,0,0,110
"""

_SYS_MEASURES = """[mCPU]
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
"""

def system_rings():
    """Three thin rings with the value inside."""
    out = [header("System"), _SYS_MEASURES]
    for i, (label, m) in enumerate((("CPU", "mCPU"), ("RAM", "mRAM"), ("GPU", "mGPUv"))):
        x = i * 92
        out.append(f"""[R{i}]
Meter=Roundline
MeasureName={m}
X={x}
Y=0
W=76
H=76
StartAngle=4.712
RotationAngle=6.283
LineStart=31
LineLength=35
LineColor=#Latte#
Solid=1
AntiAlias=1

[RB{i}]
Meter=Shape
X={x}
Y=0
Shape=Ellipse 38,38,33 | Fill Color 0,0,0,0 | StrokeWidth 4 | Stroke Color 255,240,220,26

[V{i}]
Meter=String
MeasureName={m}
Text=%1%
Percentual=1
NumOfDecimals=0
X={x + 38}
Y=24
StringAlign=Center
FontFace=#Font#
FontWeight=600
FontSize=12
FontColor=#CreamHi#
AntiAlias=1

{caption(f"L{i}", label, x + 38, 86, 8, "#Muted#", "StringAlign=Center\n")}""")
    return "\n".join(out)

def system_text():
    """A single line of numbers."""
    return header("System") + _box(300, 20) + _SYS_MEASURES + """
[mCPUt]
Measure=Calc
Formula=mCPU

[Line]
Meter=String
MeasureName=mCPU
MeasureName2=mRAM
MeasureName3=mGPUv
Text=CPU %1%    RAM %2%    GPU %3%
Percentual=1
NumOfDecimals=0
X=0
Y=0
FontFace=#FontText#
FontWeight=600
FontSize=10
FontColor=#Cream#,210
InlineSetting=CharacterSpacing | 0.6
InlineSetting2=Color | #Muted#
InlinePattern2=(CPU|RAM|GPU)
AntiAlias=1
"""

def lyrics_line(w=900):
    """Karaoke bar: the current line big and centred, the next one small beneath it."""
    c = w // 2
    shadow = "StringEffect=Shadow\nFontEffectColor=0,0,0,150\n"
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
Nudge=0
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
H=96
SolidColor=0,0,0,1
""" + nudge() + f"""

[L3]
Meter=String
Text=#L3#
DynamicVariables=1
X={c}
Y=(#Shift#*0.5)
W={w}
StringAlign=Center
ClipString=2
FontFace=#Font#
FontWeight=800
FontSize=24
FontColor=255,255,255,#CurA#
{shadow}AntiAlias=1

[L4]
Meter=String
Text=#L4#
DynamicVariables=1
X={c}
Y=8R
W={w}
StringAlign=Center
ClipString=1
FontFace=#Font#
FontWeight=600
FontSize=13
FontColor=255,255,255,120
{shadow}AntiAlias=1
"""

LABEL_COLS, LABEL_CELL = 5, 76

def shelf_labeled(title, items):
    """Roomier panels: bigger icons with their names underneath."""
    cols, cell, icon = LABEL_COLS, LABEL_CELL, 40
    w = cols * cell + PAD * 2
    rows = (len(items) + cols - 1) // cols
    h = HEAD + rows * (cell + 6) + PAD - 10
    out = [header(title), card_bg(w, h), caption("Title", title, PAD + 2, 13),
           caption("Count", str(len(items)), w - PAD - 2, 13, color="#Muted#,150", extra="StringAlign=Right\n")]
    for i, it in enumerate(items):
        cx, cy = PAD + (i % cols) * cell, HEAD - 6 + (i // cols) * (cell + 6)
        ix = cx + (cell - icon) // 2
        out.append(f"""[H{i}]
Meter=Shape
Shape=Rectangle {cx+3},{cy},{cell-6},{cell+2},12 | Fill Color 255,240,220,22 | StrokeWidth 1 | Stroke Color 255,240,220,30
Hidden=1

[I{i}]
Meter=Image
ImageName=#@#icons\\{it['icon']}
X={ix}
Y={cy + 6}
W={icon}
H={icon}
PreserveAspectRatio=1
AntiAlias=1
MouseOverAction=[!ShowMeter H{i}][!Redraw]
MouseLeaveAction=[!HideMeter H{i}][!Redraw]
LeftMouseUpAction=["{it['path']}"]

[T{i}]
Meter=String
Text={it['label']}
X={cx + cell // 2}
Y={cy + icon + 12}
W={cell - 6}
StringAlign=Center
ClipString=1
FontFace=#FontText#
FontSize=8
FontColor=#Cream#,200
AntiAlias=1
""")
    return "\n".join(out), h, w


def _box(w, h):
    """An invisible meter that fixes the skin's size, so text that grows later is never clipped."""
    return f"""[Box]
Meter=Image
W={w}
H={h}
SolidColor=0,0,0,1

"""

# ---- v2.2 widget versions ---------------------------------------------------------------------------
def clock_dial(name, size=220):
    """An analog clock: a glass dial, twelve ticks, smooth hands and the date inside."""
    import math
    c, R = size // 2, size // 2 - 6
    ticks = []
    for i in range(12):
        a = i * math.pi / 6
        r0 = R - (16 if i % 3 == 0 else 10)
        x0, y0 = c + r0 * math.sin(a), c - r0 * math.cos(a)
        x1, y1 = c + (R - 5) * math.sin(a), c - (R - 5) * math.cos(a)
        wdt = 2.5 if i % 3 == 0 else 1.2
        ticks.append(f"Shape{i + 3}=Line {x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f} | StrokeWidth {wdt} | Stroke Color #Cream#,{200 if i % 3 == 0 else 110} | StrokeStartCap Round | StrokeEndCap Round")
    hand = lambda n, length, width, color, rem, start=-10: f"""[{n}]
Meter=Roundline
MeasureName=mT
X=0
Y=0
W={size}
H={size}
StartAngle=4.71239
RotationAngle=6.28319
LineStart={start}
LineLength={length}
LineWidth={width}
LineColor={color}
ValueRemainder={rem}
AntiAlias=1
"""
    return header("Clock") + f"""
[mT]
Measure=Time

[mDay]
Measure=Time
Format=%a %#d

[Face]
Meter=Shape
Shape=Ellipse {c},{c},{R} | Fill RadialGradient Glass | StrokeWidth 1 | Stroke Color #GlassStroke#
Glass=0,0 | 255,244,228,30 ; 0.0 | 26,18,14,150 ; 1.0
Shape2=Ellipse {c},{c - 2},{R - 1} | Fill Color 0,0,0,0 | StrokeWidth 1 | Stroke Color 255,250,242,30
{chr(10).join(ticks)}

[Day]
Meter=String
MeasureName=mDay
X={c}
Y={c + R // 3}
StringAlign=Center
FontFace=#FontText#
FontWeight=600
FontSize=9
FontColor=#Latte#
StringCase=Upper
InlineSetting=CharacterSpacing | 1.4
AntiAlias=1

{hand("Hour", round(R * 0.52), 5, "#CreamHi#", 43200)}
{hand("Minute", round(R * 0.80), 3, "#Cream#", 3600)}
{hand("Second", round(R * 0.86), 1.4, "#Latte#", 60, -18)}
[Pin]
Meter=Shape
Shape=Ellipse {c},{c},5 | Fill Color #Latte# | StrokeWidth 2 | Stroke Color 20,14,11,200
"""

def clock_digital(name):
    """A 24-hour digital clock with seconds, in a tabular face."""
    return header("Clock") + _box(330, 112) + """
[mHM]
Measure=Time
Format=%H:%M

[mS]
Measure=Time
Format=%S

[mDate]
Measure=Time
Format=%a %d %b

[HM]
Meter=String
MeasureName=mHM
X=0
Y=0
FontFace=Cascadia Mono
FontWeight=300
FontSize=60
FontColor=#CreamHi#
AntiAlias=1
InlineSetting=Shadow | 0 | 2 | 12 | 0,0,0,110

[S]
Meter=String
MeasureName=mS
X=6R
Y=20r
FontFace=Cascadia Mono
FontWeight=400
FontSize=22
FontColor=#Latte#
AntiAlias=1

[Date]
Meter=String
MeasureName=mDate
X=4
Y=90
FontFace=#FontText#
FontWeight=600
FontSize=10
FontColor=#Cream#,190
StringCase=Upper
InlineSetting=CharacterSpacing | 2
InlineSetting2=Shadow | 0 | 1 | 4 | 0,0,0,90
AntiAlias=1
"""

def clock_date(name):
    """A calendar page: a big day number with the weekday, month and time beside it."""
    return header("Clock") + _box(380, 130) + f"""
[mD]
Measure=Time
Format=%#d

[mW]
Measure=Time
Format=%A

[mMY]
Measure=Time
Format=%B %Y

[mT]
Measure=Time
Format=%#I:%M %p

[D]
Meter=String
MeasureName=mD
X=0
Y=0
FontFace=#Font#
FontWeight=200
FontSize=84
FontColor=#CreamHi#
AntiAlias=1
InlineSetting=Shadow | 0 | 2 | 12 | 0,0,0,110

{caption("W", "[mW]", "18R", "30r", 11, "#Latte#", "DynamicVariables=1\\nInlineSetting2=Shadow | 0 | 1 | 4 | 0,0,0,90\\n")}
[MY]
Meter=String
MeasureName=mMY
X=0r
Y=4R
FontFace=#Font#
FontSize=15
FontColor=#Cream#,230
AntiAlias=1
InlineSetting=Shadow | 0 | 1 | 4 | 0,0,0,90

[T]
Meter=String
MeasureName=mT
X=0r
Y=6R
FontFace=#FontText#
FontSize=11
FontColor=#Cream#,160
AntiAlias=1
"""

WORDS_LUA = """-- Espresso word clock: the time as a sentence, rounded to five minutes
local N = {"twelve","one","two","three","four","five","six","seven","eight","nine","ten","eleven"}
local MW = {[5]="five",[10]="ten",[20]="twenty",[25]="twenty-five"}
function Update()
  local t = os.date("*t")
  local r = math.floor((t.min + 2) / 5) * 5
  local h = t.hour
  if r > 30 then h = h + 1 end
  local name = N[(h % 12) + 1]
  if r == 0 or r == 60 then return name .. " o'clock"
  elseif r == 15 then return "quarter past " .. name
  elseif r == 30 then return "half past " .. name
  elseif r == 45 then return "quarter to " .. name
  elseif r < 30 then return MW[r] .. " past " .. name
  else return MW[60 - r] .. " to " .. name end
end
"""

def clock_words(name):
    """The time as a sentence: "quarter past three", with the date underneath."""
    who = f", {name}" if name else ""
    return header("Clock") + _box(460, 130) + f"""
[mWords]
Measure=Script
ScriptFile=#CURRENTPATH#words.lua

[mDate]
Measure=Time
Format=%A, %B %#d

{_greet_measure(who)}
{caption("Greet", "Hello" + who, 2, 0, 9, "#Latte#", "InlineSetting2=Shadow | 0 | 1 | 4 | 0,0,0,90\n")}
[Words]
Meter=String
MeasureName=mWords
Text=it's %1
X=0
Y=4R
W=460
ClipString=2
FontFace=#Font#
FontWeight=300
FontSize=34
FontColor=#CreamHi#
InlineSetting=Shadow | 0 | 2 | 12 | 0,0,0,110
InlineSetting2=Color | #Latte#
InlinePattern2=^it's
AntiAlias=1

[Date]
Meter=String
MeasureName=mDate
X=2
Y=6R
FontFace=#FontText#
FontSize=12
FontColor=#Cream#,190
AntiAlias=1
InlineSetting=Shadow | 0 | 1 | 4 | 0,0,0,90
"""

MONTH_LUA = """-- Espresso calendar: this month as a grid (or this week as a strip), today highlighted
local mode = "grid"
local last = nil
function Initialize()
  mode = SELF:GetOption("Mode", "grid")
end
local function today_pattern(d)
  return "(?<![0-9])" .. d .. "(?![0-9])"
end
function Update()
  local t = os.date("*t")
  if last ~= t.day then
    last = t.day
    SKIN:Bang("!SetOption", "Days", "InlinePattern2", today_pattern(t.day))
    SKIN:Bang("!SetOption", "Days", "InlinePattern3", today_pattern(t.day))
  end
  local first = os.time{year = t.year, month = t.month, day = 1}
  local lead = (tonumber(os.date("%w", first)) + 6) % 7
  local days = tonumber(os.date("%d", os.time{year = t.year, month = t.month + 1, day = 0}))
  if mode == "strip" then
    local wd = (t.wday + 5) % 7
    local out = {}
    for i = 0, 6 do
      local d = os.date("*t", os.time{year = t.year, month = t.month, day = t.day - wd + i})
      out[#out + 1] = string.format("%3d ", d.day)
    end
    return table.concat(out)
  end
  local out, line = {}, string.rep("    ", lead)
  local col = lead
  for d = 1, days do
    line = line .. string.format("%3d ", d)
    col = col + 1
    if col == 7 then out[#out + 1] = line; line = ""; col = 0 end
  end
  if line ~= "" then out[#out + 1] = line end
  return table.concat(out, "\\n")
end
"""

def month_grid(w=270, h=232):
    """A glass card with this month's calendar, today in bold."""
    return header("Calendar", 1000) + card_bg(w, h) + f"""
[mMonth]
Measure=Time
Format=%B %Y

[mCal]
Measure=Script
ScriptFile=#CURRENTPATH#calendar.lua
Mode=grid

{caption("Title", "[mMonth]", PAD + 4, 13, 9, "#Latte#", "DynamicVariables=1\n")}
[Head]
Meter=String
Text=" Mo  Tu  We  Th  Fr  Sa  Su"
X={PAD}
Y=40
FontFace=Cascadia Mono
FontSize=9
FontColor=#Muted#
AntiAlias=1

[Days]
Meter=String
MeasureName=mCal
X={PAD}
Y=8R
FontFace=Cascadia Mono
FontSize=9
FontColor=#Cream#,200
InlineSetting=Shadow | 0 | 1 | 3 | 0,0,0,60
InlineSetting2=Color | #CreamHi#
InlinePattern2=(?!)
InlineSetting3=Weight | 800
InlinePattern3=(?!)
AntiAlias=1
"""

def month_strip(w=320, h=58):
    """This week on one line, today in bold."""
    return header("Calendar", 1000) + _box(w, h) + f"""
[mCal]
Measure=Script
ScriptFile=#CURRENTPATH#calendar.lua
Mode=strip

[Head]
Meter=String
Text=" Mo  Tu  We  Th  Fr  Sa  Su"
X=0
Y=0
FontFace=Cascadia Mono
FontSize=10
FontColor=#Muted#
AntiAlias=1
InlineSetting=Shadow | 0 | 1 | 4 | 0,0,0,90

[Days]
Meter=String
MeasureName=mCal
X=0
Y=4R
FontFace=Cascadia Mono
FontSize=12
FontColor=#Cream#,190
InlineSetting=Shadow | 0 | 1 | 4 | 0,0,0,90
InlineSetting2=Color | #CreamHi#
InlinePattern2=(?!)
InlineSetting3=Weight | 800
InlinePattern3=(?!)
AntiAlias=1
"""

def system_graph(w=RIGHT_W, h=124):
    """A glass card with a live history graph of CPU and graphics load."""
    gw = w - PAD * 2
    return header("System") + card_bg(w, h) + _SYS_MEASURES + f"""
{caption("Cap", "Activity", PAD + 2, 13, 8)}
[Vals]
Meter=String
MeasureName=mCPU
MeasureName2=mGPUv
MeasureName3=mRAM
Text=CPU %1%   GPU %2%   RAM %3%
Percentual=1
NumOfDecimals=0
X={w - PAD - 2}
Y=11
StringAlign=Right
FontFace=#FontText#
FontWeight=600
FontSize=9
FontColor=#Cream#
InlineSetting=Color | #Muted#
InlinePattern=(CPU|GPU|RAM)
AntiAlias=1

[Grid]
Meter=Shape
Shape=Line {PAD},{h - 16},{w - PAD},{h - 16} | StrokeWidth 1 | Stroke Color 255,240,220,22
Shape2=Line {PAD},{(h + 36) // 2},{w - PAD},{(h + 36) // 2} | StrokeWidth 1 | Stroke Color 255,240,220,12

[Graph]
Meter=Line
MeasureName=mCPU
MeasureName2=mGPUv
LineCount=2
LineColor=#Latte#
LineColor2=#Muted#,170
X={PAD}
Y=36
W={gw}
H={h - 52}
AutoScale=0
AntiAlias=1
"""

def system_numbers():
    """Three big numbers with small labels: readable from across the room."""
    out = [header("System"), _box(330, 84), _SYS_MEASURES]
    for i, (label, m) in enumerate((("CPU", "mCPU"), ("RAM", "mRAM"), ("GPU", "mGPUv"))):
        x = i * 110
        out.append(f"""[V{i}]
Meter=String
MeasureName={m}
Text=%1
Percentual=1
NumOfDecimals=0
X={x}
Y=0
FontFace=#Font#
FontWeight=200
FontSize=40
FontColor=#CreamHi#
AntiAlias=1
InlineSetting=Shadow | 0 | 2 | 10 | 0,0,0,110

[P{i}]
Meter=String
Text=%
X=2R
Y=12r
FontFace=#Font#
FontWeight=400
FontSize=14
FontColor=#Latte#
AntiAlias=1

{caption(f"L{i}", label, x + 3, 64, 8, "#Muted#")}""")
    return "\n".join(out)

WEATHER_MEASURES = """[mW]
Measure=WebParser
URL=https://wttr.in/?format=%t|%C|%l|%f|%h|%w&m
UserAgent=curl/8.0
RegExp=(?siU)^(.*)\\|(.*)\\|(.*)\\|(.*)\\|(.*)\\|(.*)$
UpdateRate=1200
FinishAction=[!UpdateMeter *][!Redraw]

[mTemp]
Measure=WebParser
URL=[mW]
StringIndex=1
RegExpSubstitute=1
Substitute="^\\+":"","C$":"","^$":"--"

[mCond]
Measure=WebParser
URL=[mW]
StringIndex=2
Substitute="":"Checking the weather"

[mLoc]
Measure=WebParser
URL=[mW]
StringIndex=3
RegExpSubstitute=1
Substitute=",.*$":""

[mFeel]
Measure=WebParser
URL=[mW]
StringIndex=4
RegExpSubstitute=1
Substitute="^\\+":"","C$":""

[mHum]
Measure=WebParser
URL=[mW]
StringIndex=5

[mWind]
Measure=WebParser
URL=[mW]
StringIndex=6
"""

def weather_glance():
    """One line: temperature, sky and place."""
    return header("Weather") + _box(380, 26) + WEATHER_MEASURES + """
[Line]
Meter=String
MeasureName=mTemp
MeasureName2=mCond
MeasureName3=mLoc
Text=%1  %2  ·  %3
X=0
Y=0
FontFace=#FontText#
FontWeight=600
FontSize=11
FontColor=#Cream#,230
InlineSetting=Shadow | 0 | 1 | 5 | 0,0,0,110
InlineSetting2=Size | 15
InlinePattern2=^[^ ]*
InlineSetting3=Color | #CreamHi#
InlinePattern3=^[^ ]*
InlineSetting4=Color | #Muted#
InlinePattern4=·.*$
AntiAlias=1
"""

def weather_card(w=260, h=124):
    """A glass card: big temperature, the sky, where you are, and feels-like / humidity / wind."""
    return header("Weather") + card_bg(w, h) + WEATHER_MEASURES + f"""
{caption("Loc", "[mLoc]", PAD + 2, 13, 8, extra="DynamicVariables=1\\nW=" + str(w - PAD * 2) + "\\nClipString=1\\n")}
[Temp]
Meter=String
MeasureName=mTemp
X={PAD}
Y=28
FontFace=#Font#
FontWeight=200
FontSize=34
FontColor=#CreamHi#
AntiAlias=1

[Cond]
Meter=String
MeasureName=mCond
X=10R
Y=44
W={w - 130}
ClipString=1
FontFace=#FontText#
FontWeight=600
FontSize=11
FontColor=#Cream#
AntiAlias=1

[Extra]
Meter=String
MeasureName=mFeel
MeasureName2=mHum
MeasureName3=mWind
Text=Feels %1    Humidity %2    Wind %3
X={PAD + 2}
Y={h - 28}
W={w - PAD * 2}
ClipString=1
FontFace=#FontText#
FontSize=8
FontColor=#Muted#
AntiAlias=1
"""

# ---- v2.4: big widgets, Now Playing and Photo frame -----------------------------------------------
GLASS_FILL = "255,244,228,26 ; 0.0 | 26,18,14,165 ; 0.45 | 20,14,11,185 ; 1.0"

def glass(name, w, h, r=22, x=0, y=0):
    """A glass panel (fill, hairline rim, top highlight) at x,y."""
    return f"""[{name}]
Meter=Shape
X={x}
Y={y}
{liquid(w, h, r)}
"""

def clock_flip(name):
    """Two big glass tiles, hours and minutes, split across the middle like a flip clock."""
    tw, th, gap = 160, 172, 14
    tile = lambda n, x, m: glass(f"{n}Bg", tw, th, 20, x) + f"""[{n}Cut]
Meter=Shape
X={x}
Y=0
Shape=Line 0,{th // 2},{tw},{th // 2} | StrokeWidth 2 | Stroke Color 0,0,0,130

[{n}]
Meter=String
MeasureName={m}
X={x + tw // 2}
Y={th // 2}
StringAlign=CenterCenter
FontFace=#Font#
FontWeight=700
FontSize=88
FontColor=#CreamHi#
InlineSetting=Shadow | 0 | 3 | 14 | 0,0,0,150
AntiAlias=1

"""
    return header("Clock") + _box(tw * 2 + gap, th + 40) + """[mH]
Measure=Time
Format=%H

[mM]
Measure=Time
Format=%M

[mDate]
Measure=Time
Format=%A  %#d %B

""" + tile("H", 0, "mH") + tile("Mi", tw + gap, "mM") + f"""[Date]
Meter=String
MeasureName=mDate
X={tw + gap // 2}
Y={th + 14}
StringAlign=Center
FontFace=#FontText#
FontWeight=600
FontSize=10
FontColor=#Latte#
StringCase=Upper
InlineSetting=CharacterSpacing | 2.4
InlineSetting2=Shadow | 0 | 1 | 4 | 0,0,0,110
AntiAlias=1
"""

def clock_poster(name):
    """The time as a huge, bold statement: hours in cream, minutes in the theme's accent."""
    return header("Clock") + _box(720, 270) + """[mT]
Measure=Time
Format=%#I:%M

[mDay]
Measure=Time
Format=%A, %B %#d

[Day]
Meter=String
MeasureName=mDay
X=360
Y=0
StringAlign=Center
FontFace=#FontText#
FontWeight=700
FontSize=13
FontColor=#Latte#
StringCase=Upper
InlineSetting=CharacterSpacing | 3
InlineSetting2=Shadow | 0 | 1 | 6 | 0,0,0,120
AntiAlias=1

[Time]
Meter=String
MeasureName=mT
X=360
Y=6R
StringAlign=Center
FontFace=#Font#
FontWeight=800
FontSize=148
FontColor=#CreamHi#
InlineSetting=Shadow | 0 | 4 | 26 | 0,0,0,175
InlineSetting2=CharacterSpacing | -6
InlineSetting3=Color | #Latte#
InlinePattern3=:.*$
AntiAlias=1
"""

def system_gauges():
    """Three large rings you can read from across the room."""
    out = [header("System"), _box(456, 176), _SYS_MEASURES]
    d, R, step = 132, 58, 162
    for i, (label, m) in enumerate((("CPU", "mCPU"), ("Memory", "mRAM"), ("Graphics", "mGPUv"))):
        x = i * step
        out.append(f"""[T{i}]
Meter=Shape
X={x}
Y=0
Shape=Ellipse {d // 2},{d // 2},{R} | Fill Color 0,0,0,0 | StrokeWidth 11 | Stroke Color 255,240,220,24
Shape2=Ellipse {d // 2},{d // 2},{R - 14} | Fill Color 20,14,11,110 | StrokeWidth 0

[R{i}]
Meter=Roundline
MeasureName={m}
X={x}
Y=0
W={d}
H={d}
StartAngle=4.712
RotationAngle=6.283
LineStart={R - 5.5}
LineLength={R + 5.5}
LineColor=#Latte#
Solid=1
AntiAlias=1

[V{i}]
Meter=String
MeasureName={m}
Text=%1
Percentual=1
NumOfDecimals=0
X={x + d // 2}
Y={d // 2}
StringAlign=CenterCenter
FontFace=#Font#
FontWeight=700
FontSize=30
FontColor=#CreamHi#
InlineSetting=Shadow | 0 | 2 | 8 | 0,0,0,120
AntiAlias=1

{caption(f"L{i}", label, x + d // 2, d + 14, 9, "#Cream#,200", "StringAlign=Center\n")}""")
    return "\n".join(out)

def weather_hero(w=360, h=190):
    """A huge temperature, the sky in words and the place, plus feels-like and humidity."""
    return header("Weather") + _box(w, h) + WEATHER_MEASURES + f"""
[Temp]
Meter=String
MeasureName=mTemp
Text=%1°
X=0
Y=0
FontFace=#Font#
FontWeight=300
FontSize=92
FontColor=#CreamHi#
InlineSetting=Shadow | 0 | 3 | 14 | 0,0,0,120
AntiAlias=1

[Cond]
Meter=String
MeasureName=mCond
X=6
Y=-8R
W={w}
ClipString=1
FontFace=#Font#
FontWeight=600
FontSize=17
FontColor=#Cream#
InlineSetting=Shadow | 0 | 1 | 6 | 0,0,0,120
AntiAlias=1

[More]
Meter=String
MeasureName=mLoc
MeasureName2=mFeel
MeasureName3=mHum
Text=%1  ·  feels %2°  ·  %3 humidity
X=6
Y=6R
W={w}
ClipString=1
FontFace=#FontText#
FontWeight=600
FontSize=10
FontColor=#Latte#
InlineSetting=Shadow | 0 | 1 | 4 | 0,0,0,110
AntiAlias=1
"""

# Rainmeter's !WriteKeyValue only writes into a file that already exists inside the Skins folder,
# so the buttons write next to the skin and write() creates the file with it.
MEDIA_CMD = "#CURRENTPATH#cmd.ini"
CMD_INI = "[Variables]\nCmd=\n"

def _media_btn(name, x, y, glyph, cmd, size=15):
    """A control the media helper carries out: the click writes a numbered command it watches for."""
    return f"""[{name}]
Meter=String
Text={glyph}
DynamicVariables=1
X={x}
Y={y}
StringAlign=CenterCenter
FontFace=Segoe Fluent Icons
FontSize={size}
FontColor=#CreamHi#,230
SolidColor=0,0,0,1
Padding=8,6,8,6
AntiAlias=1
MouseOverAction=[!SetOption {name} FontColor "#Latte#"][!UpdateMeter {name}][!Redraw]
MouseLeaveAction=[!SetOption {name} FontColor "#CreamHi#,230"][!UpdateMeter {name}][!Redraw]
LeftMouseUpAction={_media_act(cmd)}

"""

def _media_act(cmd):
    return f'[!SetVariable CmdN (#CmdN#+1)][!WriteKeyValue Variables Cmd "{cmd}|#CmdN#" "{MEDIA_CMD}"]'

def _media_seek(x, y, w):
    """A click anywhere on the progress bar jumps to that point of the song."""
    return f"""[Seek]
Meter=Shape
X={x}
Y={y - 7}
Shape=Rectangle 0,0,{w},18 | Fill Color 0,0,0,1 | StrokeWidth 0
LeftMouseUpAction={_media_act("seek:$MouseX:%$")}
ToolTipText=Click to jump to this point

"""

OPEN_PLAYER = f"LeftMouseUpAction={_media_act('open')}\nToolTipText=Open the player\n"

MUSIC_VARS = """[Variables]
Title=Nothing playing
Artist=Play something and it shows up here
Art=
Prog=0
Time=
Cur=
Dur=
Playing=0
Glyph=\ue768
CmdN=0

"""

def music_album(w=320, h=440):
    """Now Playing as a big card: cover art, song, artist, a progress bar and controls."""
    a = w - 40
    return header("Music", 1000) + MUSIC_VARS + glass("Bg", w, h, 26) + f"""[ArtMask]
Meter=Shape
X=20
Y=20
Shape=Rectangle 0,0,{a},{a},16 | Fill Color 255,255,255,255 | StrokeWidth 0

[ArtEmpty]
Meter=Shape
X=20
Y=20
Shape=Rectangle 0,0,{a},{a},16 | Fill LinearGradient E | StrokeWidth 0
E=135 | #Latte#,90 ; 0.0 | 20,14,11,200 ; 1.0

[Art]
Meter=Image
ImageName=#Art#
DynamicVariables=1
Container=ArtMask
W={a}
H={a}
PreserveAspectRatio=2

[ArtHit]
Meter=Shape
X=20
Y=20
Shape=Rectangle 0,0,{a},{a},16 | Fill Color 0,0,0,1 | StrokeWidth 0
{OPEN_PLAYER}
[Title]
Meter=String
Text=#Title#
DynamicVariables=1
X=22
Y={a + 34}
W={a}
ClipString=1
FontFace=#Font#
FontWeight=700
FontSize=15
FontColor=#CreamHi#
AntiAlias=1

[Artist]
Meter=String
Text=#Artist#
DynamicVariables=1
X=22
Y=2R
W={a}
ClipString=1
FontFace=#FontText#
FontWeight=600
FontSize=10
FontColor=#Cream#,170
AntiAlias=1

[Track]
Meter=Shape
DynamicVariables=1
X=22
Y={h - 70}
Shape=Rectangle 0,0,{a - 4},4,2 | Fill Color 255,240,220,40 | StrokeWidth 0
Shape2=Rectangle 0,0,(Max(#Prog#,0.01)*{a - 4}),4,2 | Fill Color #Latte# | StrokeWidth 0

[Cur]
Meter=String
Text=#Cur#
DynamicVariables=1
X=22
Y={h - 62}
FontFace=#FontText#
FontSize=8
FontColor=#Cream#,140
AntiAlias=1

[Dur]
Meter=String
Text=#Dur#
DynamicVariables=1
X={w - 22}
Y={h - 62}
StringAlign=Right
FontFace=#FontText#
FontSize=8
FontColor=#Cream#,140
AntiAlias=1

""" + _media_seek(22, h - 70, a - 4) + _media_btn("Prev", w // 2 - 62, h - 30, "\ue892", "prev") + _media_btn("Play", w // 2, h - 30, "#Glyph#", "toggle", 20) \
        + _media_btn("Next", w // 2 + 62, h - 30, "\ue893", "next")

def music_mini(w=400, h=78):
    """Now Playing as a slim pill: small cover, song, artist, a progress line you can click, and controls."""
    tw = w - h - 128
    return header("Music", 1000) + MUSIC_VARS + glass("Bg", w, h, h // 2) + f"""[ArtMask]
Meter=Shape
X=12
Y=12
Shape=Rectangle 0,0,{h - 24},{h - 24},{(h - 24) // 2} | Fill Color 255,255,255,255 | StrokeWidth 0

[ArtEmpty]
Meter=Shape
X=12
Y=12
Shape=Ellipse {(h - 24) // 2},{(h - 24) // 2},{(h - 24) // 2} | Fill Color #Latte#,90 | StrokeWidth 0

[Art]
Meter=Image
ImageName=#Art#
DynamicVariables=1
Container=ArtMask
W={h - 24}
H={h - 24}
PreserveAspectRatio=2

[ArtHit]
Meter=Shape
X=12
Y=12
Shape=Ellipse {(h - 24) // 2},{(h - 24) // 2},{(h - 24) // 2} | Fill Color 0,0,0,1 | StrokeWidth 0
{OPEN_PLAYER}
[Title]
Meter=String
Text=#Title#
DynamicVariables=1
X={h}
Y=14
W={tw}
SolidColor=0,0,0,1
{OPEN_PLAYER}
ClipString=1
FontFace=#Font#
FontWeight=700
FontSize=12
FontColor=#CreamHi#
AntiAlias=1

[Artist]
Meter=String
Text=#Artist#
DynamicVariables=1
X={h}
Y=1R
W={tw}
ClipString=1
FontFace=#FontText#
FontWeight=600
FontSize=9
FontColor=#Cream#,160
AntiAlias=1

[Track]
Meter=Shape
DynamicVariables=1
X={h}
Y={h - 17}
Shape=Rectangle 0,0,{tw},3,1.5 | Fill Color 255,240,220,36 | StrokeWidth 0
Shape2=Rectangle 0,0,(Max(#Prog#,0.01)*{tw}),3,1.5 | Fill Color #Latte# | StrokeWidth 0

""" + _media_seek(h, h - 17, tw) + _media_btn("Prev", w - 110, h // 2, "\ue892", "prev", 13) \
        + _media_btn("Play", w - 70, h // 2, "#Glyph#", "toggle", 18) + _media_btn("Next", w - 30, h // 2, "\ue893", "next", 13)

PHOTO_EXTS = "*.jpg;*.jpeg;*.png;*.bmp"

def photo(folder, style="frame"):
    """A photo from a folder (Pictures by default), a new one every 10 minutes; click for the next one."""
    w, h = PHOTO_SIZE[style]
    pad = 14 if style == "polaroid" else 0
    ph = h - (58 if style == "polaroid" else 0) - pad
    pw = w - pad * 2
    r = 6 if style == "polaroid" else 22
    bg = (f"""[Card]
Meter=Shape
Shape=Rectangle 0,0,{w},{h},10 | Fill Color 244,244,244,250 | StrokeWidth 0

""" if style == "polaroid" else "")
    name = (r"""[mName]
Measure=String
String=[mPic]
DynamicVariables=1
RegExpSubstitute=1
Substitute="^.*\\":"","\.[^.]*$":"","_by_.*$":"","[_-]":" "

[Name]
Meter=String
MeasureName=mName
X=""" + str(w // 2) + f"""
Y={h - 40}
W={w - 30}
StringAlign=Center
ClipString=1
FontFace=Segoe Print
FontSize=12
FontColor=50,50,50,230
AntiAlias=1

""") if style == "polaroid" else ""
    return header("Photo", 1000) + f"""[mPic]
Measure=Plugin
Plugin=QuotePlugin
PathName={folder}
Subfolders=1
FileFilter={PHOTO_EXTS}
UpdateDivider=600

{bg}[Mask]
Meter=Shape
X={pad}
Y={pad}
Shape=Rectangle 0,0,{pw},{ph},{r} | Fill Color 255,255,255,255 | StrokeWidth 0

[Pic]
Meter=Image
MeasureName=mPic
Container=Mask
W={pw}
H={ph}
PreserveAspectRatio=2
LeftMouseUpAction=[!UpdateMeasure mPic][!UpdateMeter *][!Redraw]
ToolTipText=Click for another photo

[Rim]
Meter=Shape
X={pad}
Y={pad}
Shape=Rectangle 0.5,0.5,{pw - 1},{ph - 1},{r} | Fill Color 0,0,0,0 | StrokeWidth 1 | Stroke Color 255,255,255,{40 if not pad else 0}

{name}"""

# ---- versions, sizes and layouts ------------------------------------------------------------------
VERSIONS = {   # widget -> version id -> (title, description)
    "clock":   {"classic": ("Classic", "Greeting, thin time and date"),
                "hero":    ("Hero", "A huge thin clock, centred"),
                "poster":  ("Poster", "The time as a giant bold statement, minutes in your accent"),
                "flip":    ("Flip", "Two big glass tiles, like a flip clock"),
                "dial":    ("Dial", "An analog clock on a glass dial"),
                "digital": ("Digital", "24-hour time with seconds"),
                "stack":   ("Stack", "Big bold hours over minutes"),
                "date":    ("Calendar", "A big day number with the month beside it"),
                "words":   ("Words", "The time as a sentence: quarter past three"),
                "line":    ("Line", "One quiet line of text")},
    "system":  {"gauges":  ("Gauges", "Three big rings you can read across the room"),
                "strip":   ("Strip", "Three slim bars in a glass strip"),
                "rings":   ("Rings", "Three small rings with the value inside"),
                "graph":   ("Graph", "A live history of CPU and graphics load"),
                "numbers": ("Numbers", "Three big numbers"),
                "text":    ("Text", "A single line of numbers")},
    "music":   {"album":   ("Album", "Big cover art, the song, a progress bar and controls"),
                "mini":    ("Mini", "A slim pill: small cover, song and play/pause")},
    "lyrics":  {"float":   ("Floating", "No background; the current line lit up, the rest fading"),
                "stage":   ("Stage", "Floating, centred and larger: lyrics as the main event"),
                "card":    ("Card", "Spotify's lyrics view, coloured from the album art"),
                "line":    ("Karaoke", "One big line with the next one underneath"),
                "side":    ("Side", "Floating, aligned to the right edge")},
    "photo":   {"frame":   ("Frame", "A big landscape photo with rounded corners"),
                "portrait": ("Portrait", "A tall photo"),
                "polaroid": ("Polaroid", "A photo on a white card, its name written underneath")},
    "weather": {"hero":    ("Big", "A huge temperature with the sky, place and humidity"),
                "card":    ("Card", "A glass card with feels-like, humidity and wind"),
                "glance":  ("Glance", "Temperature, sky and place on one line")},
    "month":   {"grid":    ("Month", "This month in a glass card, today in bold"),
                "strip":   ("Week", "This week on one line")},
    "shelves": {"compact": ("Compact", "Small icons, names on hover"),
                "labeled": ("Labelled", "Bigger icons with their names"),
                "row":     ("Row", "Each panel as one wide row of icons")},
}
OPTIONAL = ("weather", "month", "music", "photo")   # off unless a layout (or you) turns them on

def _L(title, blurb, arrange, show, **v):
    base = {"clock": "classic", "system": "strip", "lyrics": "float", "shelves": "compact", "weather": "glance",
            "month": "grid", "music": "mini", "photo": "frame"}
    return {"title": title, "blurb": blurb, "arrange": arrange, **base, **v,
            "show": {w: w in show for w in VERSIONS}}

LAYOUTS = {    # nine presets that each look like a different desk
    "espresso":    _L("Espresso", "The full desk: clock and apps on the left, music and stats on the right.", "columns",
                      ("clock", "system", "lyrics", "shelves")),
    "listening":   _L("Listening", "A big album card with its lyrics beside it. For music first.", "listen",
                      ("clock", "music", "lyrics", "weather"), clock="line", music="album", lyrics="side", weather="glance"),
    "gallery":     _L("Gallery", "A big photo from your Pictures, flip clock beneath, the song in a pill.", "gallery",
                      ("clock", "photo", "music"), clock="flip", photo="frame", music="mini"),
    "zen":         _L("Zen", "A giant poster clock and one line of lyrics. Nothing else.", "center",
                      ("clock", "lyrics"), clock="poster", lyrics="line"),
    "studio":      _L("Studio", "Flip clock, big gauges, labelled apps and a lyrics card. Built for work.", "columns",
                      ("clock", "system", "lyrics", "shelves"), clock="flip", system="gauges", lyrics="card", shelves="labeled"),
    "observatory": _L("Observatory", "An analog dial, a live graph, big weather and this week.", "columns",
                      ("clock", "system", "lyrics", "weather", "month"), clock="dial", system="graph", weather="hero", month="strip"),
    "planner":     _L("Planner", "A calendar page, this month, the weather and your apps: plan the week.", "columns",
                      ("clock", "lyrics", "shelves", "weather", "month"), clock="date", lyrics="card", shelves="labeled", weather="card"),
    "cinema":      _L("Cinema", "Lyrics on stage in the middle, the song in a pill, time on one line.", "stage",
                      ("clock", "lyrics", "music"), clock="line", lyrics="stage", music="mini"),
    "terminal":    _L("Terminal", "Digital clock, big numbers, a polaroid and a karaoke line.", "minimal",
                      ("clock", "system", "lyrics", "photo"), clock="digital", system="numbers", lyrics="line", photo="polaroid"),
}
LAYOUT_ALIASES = {   # presets from before 2.4 -> the closest one now
    "nightowl": "zen", "dashboard": "studio", "concert": "cinema", "minimal": "terminal", "morning": "planner",
    "weekend": "cinema", "radio": "listening", "focus": "zen", "workbench": "studio", "lounge": "listening",
    "retro": "terminal", "breeze": "observatory", "command": "studio", "poet": "cinema"}

def widget_settings():
    p = os.path.join(os.path.expanduser("~"), ".config", "espresso", "widgets.json")
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def effective():
    """The settings in use: the chosen layout's versions, with any per-widget changes on top."""
    s = widget_settings()
    lay = s.get("layout", "espresso"); lay = LAYOUT_ALIASES.get(lay, lay)
    base = s.get("custom_layouts", {}).get(lay) or LAYOUTS.get(lay) or LAYOUTS["espresso"]
    eff = {k: (dict(v) if isinstance(v, dict) else v) for k, v in base.items()}
    for w, vs in VERSIONS.items():       # custom layouts saved before a widget existed
        if eff.get(w) not in vs:
            eff[w] = next(iter(vs))
        eff["show"].setdefault(w, w not in OPTIONAL)
    for w in VERSIONS:
        if isinstance(s.get(w), dict) and s[w].get("style") in VERSIONS[w]:
            eff[w] = s[w]["style"]
    if isinstance(s.get("show"), dict):
        eff["show"] = {**eff["show"], **s["show"]}
    if s.get("arrange"):
        eff["arrange"] = s["arrange"]
    eff["header"] = s.get("lyrics", {}).get("header", True) if isinstance(s.get("lyrics"), dict) else True
    return eff

def lyrics(eff=None):
    eff = eff or effective()
    st, on = eff["lyrics"], eff["header"]
    if st == "card":
        return lyrics_card(header_on=on), RIGHT_W, 440
    if st == "line":
        return lyrics_line(), 900, 96
    if st == "stage":
        return lyrics_float(w=880, h=460, header_on=on, center=True, scale=1.45), 880, 460
    if st == "side":
        return lyrics_float(w=440, h=440, header_on=on, right=True), 440, 440
    return lyrics_float(header_on=on), RIGHT_W, 420

CLOCK_SIZE = {"classic": (300, 140), "hero": (900, 230), "stack": (320, 210), "line": (420, 24),
              "flip": (334, 212), "poster": (720, 270),
              "dial": (220, 220), "digital": (330, 112), "date": (380, 130), "words": (460, 130)}
SYSTEM_SIZE = {"gauges": (456, 176), "strip": (RIGHT_W, 66), "rings": (260, 104), "text": (300, 20), "graph": (RIGHT_W, 124), "numbers": (330, 84)}
WEATHER_SIZE = {"glance": (380, 26), "card": (260, 124), "hero": (360, 190)}
MUSIC_SIZE = {"album": (320, 440), "mini": (400, 78)}
PHOTO_SIZE = {"frame": (640, 400), "portrait": (340, 470), "polaroid": (300, 360)}
MONTH_SIZE = {"grid": (270, 232), "strip": (320, 58)}
ROW_COLS = 10

GLASS_JSON = "glass.json"

def write(rel, text):
    p = os.path.join(SKINS, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-16") as f:  # UTF-16 so Rainmeter reads non-ASCII names
        f.write(text)
    # skins that are one glass panel from corner to corner: the media helper blurs what's behind them
    m = re.search(r"^\[Bg\]\nMeter=Shape\nX=0\nY=0\nShape=Rectangle 0\.5,0\.5,([\d.]+),([\d.]+),(\d+)", text, re.M)
    cfg = os.path.dirname(rel).replace("\\", "/")
    if rel.endswith(".ini") and cfg and "/" not in cfg:
        mp = os.path.join(SKINS, "@Resources", GLASS_JSON)
        try:
            man = json.load(open(mp, encoding="utf-8"))
        except Exception:
            man = {}
        if m:
            man[cfg] = [round(float(m[1]) + 1), round(float(m[2]) + 1), int(m[3])]
        else:
            man.pop(cfg, None)
        os.makedirs(os.path.dirname(mp), exist_ok=True)
        json.dump(man, open(mp, "w", encoding="utf-8"))

LAYOUT_VERSION = "4"   # bump when positions change, so existing installs get the new layout once

def _screen_h(sc):
    try:
        return round(ctypes.windll.user32.GetSystemMetrics(1) / sc)
    except Exception:
        return 1152

def arrange(eff, sw, sh, sizes):
    """Positions for each widget in logical px: {widget: (x, y)}; x may be 'c' to centre."""
    a, pos, on = eff["arrange"], {}, eff["show"]
    cw, ch = sizes["clock"]; sysw, sysh = sizes["system"]; lw, lh = sizes["lyrics"]
    ww, wh = sizes.get("weather", WEATHER_SIZE["glance"])
    mw, mh = sizes.get("month", MONTH_SIZE["grid"])
    uw, uh = sizes.get("music", MUSIC_SIZE["mini"])
    pw, ph = sizes.get("photo", PHOTO_SIZE["frame"])
    bottom = lambda h: sh - h - 110                     # just above the dock
    if a == "columns":
        pos["clock"] = (M, TOP)
        pos["shelves"] = (M, TOP + ch + 10)
        pos["system"] = (sw - M - sysw, TOP)
        pos["lyrics"] = (sw - M - lw, TOP + sysh + GAP + 6)
        pos["weather"] = (sw - M - ww, bottom(wh))
        pos["month"] = (sw - M - ww - GAP * 2 - mw, bottom(mh)) if on.get("weather") else (sw - M - mw, bottom(mh))
        pos["music"] = ("c", bottom(uh))
        pos["photo"] = ("c", TOP + 40)
    elif a == "center":
        pos["clock"] = ("c", round(sh * 0.22))
        pos["lyrics"] = ("c", sh - 210)
        pos["system"] = ("c", round(sh * 0.22) + ch + 20)
        pos["shelves"] = (M, TOP)
        pos["weather"] = (sw - M - ww, TOP)
        pos["month"] = (M, bottom(mh))
        pos["music"] = (sw - M - uw, bottom(uh))
        pos["photo"] = (M, TOP)
    elif a == "stage":
        pos["clock"] = (M, TOP + 6)
        pos["lyrics"] = ("c", round(sh * 0.22))
        pos["system"] = (sw - M - sysw, TOP + 8)
        pos["shelves"] = (M, TOP + 60)
        pos["weather"] = (M, bottom(wh))
        pos["month"] = (sw - M - mw, bottom(mh))
        pos["music"] = ("c", bottom(uh))
        pos["photo"] = (sw - M - pw, TOP + 60)
    elif a == "hero":
        pos["clock"] = ("c", round(sh * 0.12))
        pos["system"] = ("c", round(sh * 0.12) + ch + 14)
        pos["lyrics"] = (sw - M - lw, round(sh * 0.40))
        pos["shelves"] = (M, TOP)
        pos["weather"] = (M, bottom(wh))
        pos["month"] = (M, TOP)
        pos["music"] = (sw - M - uw, bottom(uh))
        pos["photo"] = (M, TOP + 40)
    elif a == "listen":                                  # album card and its lyrics side by side, centred
        x0 = max(M, round((sw - uw - 60 - lw) / 2))
        y0 = max(TOP + 40, round((sh - uh) / 2) - 40)
        pos["music"] = (x0, y0)
        pos["lyrics"] = (x0 + uw + 60, y0)
        pos["clock"] = (M, TOP)
        pos["system"] = (sw - M - sysw, TOP)
        pos["weather"] = (sw - M - ww, bottom(wh))
        pos["month"] = (M, bottom(mh))
        pos["shelves"] = (M, TOP + 60)
        pos["photo"] = (M, bottom(ph))
    elif a == "gallery":                                 # the photo is the centrepiece
        py = max(TOP + 30, round(sh * 0.12))
        pos["photo"] = ("c", py)
        pos["clock"] = ("c", py + ph + 28)
        pos["music"] = (sw - M - uw, bottom(uh))
        pos["system"] = (sw - M - sysw, TOP)
        pos["weather"] = (M, bottom(wh))
        pos["month"] = (M, TOP)
        pos["lyrics"] = (sw - M - lw, round(sh * 0.30))
        pos["shelves"] = (M, TOP)
    elif a == "corner":
        pos["clock"] = (sw - M - cw, sh - 150)
        pos["system"] = (M, sh - 150)
        pos["lyrics"] = ("c", sh - 220)
        pos["shelves"] = (M, TOP)
        pos["weather"] = (sw - M - ww, TOP)
        pos["month"] = (sw - M - mw, TOP + wh + GAP * 2)
        pos["music"] = ("c", TOP + 40)
        pos["photo"] = ("c", round(sh * 0.18))
    else:   # minimal
        pos["clock"] = (M, sh - 360)
        pos["system"] = (M, sh - 130)
        pos["lyrics"] = ("c", sh - 210)
        pos["shelves"] = (M, TOP)
        pos["weather"] = (sw - M - ww, TOP)
        pos["month"] = (sw - M - mw, TOP + wh + GAP * 2)
        pos["music"] = (sw - M - uw, bottom(uh))
        pos["photo"] = (sw - M - pw, TOP + (wh + GAP * 2 if on.get("weather") else 10))
    return pos

def main():
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    force = "--force-ini" in sys.argv
    sw = int(cfg.get("screen_width", 2560))
    # Rainmeter scales skins AND positions by the system DPI, so lay out in its
    # scaled units: logical screen width = physical width / scale.
    sc = float(cfg.get("scale") or _dpi_scale())
    sw, sh = round(sw / sc), _screen_h(sc)
    eff = effective()
    name = cfg.get("name", "")
    write("@Resources/Variables.inc", VARIABLES)
    write("Clock/Clock.ini", {"hero": clock_hero, "stack": clock_stack, "line": clock_line, "dial": clock_dial,
                              "digital": clock_digital, "date": clock_date, "words": clock_words,
                              "flip": clock_flip, "poster": clock_poster}.get(eff["clock"], clock)(name))
    os.makedirs(os.path.join(SKINS, "Clock"), exist_ok=True)
    open(os.path.join(SKINS, "Clock", "words.lua"), "w", encoding="ascii").write(WORDS_LUA)
    write("System/System.ini", {"rings": system_rings, "text": system_text, "graph": system_graph, "gauges": system_gauges,
                                "numbers": system_numbers}.get(eff["system"], lambda: system()[0])())
    write("Weather/Weather.ini", {"card": weather_card, "hero": weather_hero}.get(eff["weather"], weather_glance)())
    write("Music/Music.ini", music_album() if eff["music"] == "album" else music_mini())
    open(os.path.join(SKINS, "Music", "cmd.ini"), "w", encoding="utf-16").write(CMD_INI)
    folder = (widget_settings().get("photo") or {}).get("folder") or os.path.join(os.path.expanduser("~"), "Pictures")
    write("Photo/Photo.ini", photo(folder, eff["photo"]))
    write("Calendar/Calendar.ini", month_strip() if eff["month"] == "strip" else month_grid())
    open(os.path.join(SKINS, "Calendar", "calendar.lua"), "w", encoding="ascii").write(MONTH_LUA)
    ltxt, lw, lh = lyrics(eff)
    write("Lyrics/Lyrics.ini", ltxt)
    sizes = {"clock": CLOCK_SIZE[eff["clock"]], "system": SYSTEM_SIZE[eff["system"]], "lyrics": (lw, lh),
             "weather": WEATHER_SIZE[eff["weather"]], "month": MONTH_SIZE[eff["month"]],
             "music": MUSIC_SIZE[eff["music"]], "photo": PHOTO_SIZE[eff["photo"]]}
    pos = arrange(eff, sw, sh, sizes)
    if _bar_cfg().get("style") == "shell":   # the shell's sidebar sits on the left and the top bar is gone
        pos = {k: ((x + 44 if isinstance(x, int) and x < sw / 2 else x), max(30, y - 30) if isinstance(y, int) else y)
               for k, (x, y) in pos.items()}
    cell = lambda w, xy: (str(round((sw - w) / 2)) if xy[0] == "c" else str(xy[0]), str(xy[1]))
    layout = {}
    layout["Espresso\\Clock"] = (cell(sizes["clock"][0], pos["clock"]), eff["show"]["clock"])
    layout["Espresso\\System"] = (cell(sizes["system"][0], pos["system"]), eff["show"]["system"])
    layout["Espresso\\Lyrics"] = (cell(lw, pos["lyrics"]), eff["show"]["lyrics"])
    layout["Espresso\\Weather"] = (cell(sizes["weather"][0], pos["weather"]), eff["show"]["weather"])
    layout["Espresso\\Calendar"] = (cell(sizes["month"][0], pos["month"]), eff["show"]["month"])
    layout["Espresso\\Music"] = (cell(sizes["music"][0], pos["music"]), eff["show"]["music"])
    layout["Espresso\\Photo"] = (cell(sizes["photo"][0], pos["photo"]), eff["show"]["photo"])
    sx, sy = pos["shelves"]
    for n, g in enumerate(cfg["groups"]):
        for it in g["items"]:
            if not os.path.exists(os.path.join(SKINS, "@Resources", "icons", it["icon"])):
                print("warning: missing icon", it["icon"])
        folder = "".join(ch for ch in g["title"] if ch.isalnum()) or f"Group{n}"
        if eff["shelves"] == "labeled":
            txt, h, _ = shelf_labeled(g["title"], g["items"])
        elif eff["shelves"] == "row":
            txt, h = shelf(g["title"], g["items"], ROW_COLS)
        else:
            txt, h = shelf(g["title"], g["items"])
        write(f"{folder}/{folder}.ini", txt)
        layout[f"Espresso\\{folder}"] = ((str(sx), str(sy)), eff["show"]["shelves"])
        sy += h + GAP

    if os.path.exists(INI) and not force:
        print("Rainmeter.ini exists; load the skins from Rainmeter Manage, or rerun with --force-ini")
    else:
        lines = ["[Rainmeter]", "Logging=0", "DisableVersionCheck=1", "TrayIcon=0", ""]   # no tray icon: right-click a widget for Rainmeter's menu
        def slot(sec):
            # Active=N loads the Nth .ini in the skin's folder (Rainmeter sorts them case-insensitively). Music's
            # folder also holds cmd.ini (its button file), which sorts first: point at the real skin file.
            d = os.path.join(SKINS, sec.split("\\", 1)[1])
            inis = sorted((f for f in os.listdir(d) if f.lower().endswith(".ini")), key=str.lower) if os.path.isdir(d) else []
            want = os.path.basename(d).lower() + ".ini"
            return next((i + 1 for i, f in enumerate(inis) if f.lower() == want), 1)
        for sec, ((x, y), on) in layout.items():
            lines += [f"[{sec}]", f"Active={slot(sec) if on else 0}", "AlwaysOnTop=-2", "Draggable=1", "SnapEdges=1",
                      "KeepOnScreen=1", "SavePosition=1", f"WindowX={x}", f"WindowY={y}", ""]
        os.makedirs(os.path.dirname(INI), exist_ok=True)
        open(INI, "w", encoding="utf-16").write("\n".join(lines))
        print("wrote", INI)
    for k, v in layout.items():
        print(k, v)

if __name__ == "__main__":
    main()
