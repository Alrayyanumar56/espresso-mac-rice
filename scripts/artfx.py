"""Artwork engine: the 8K wallpapers, customised like the generated ones.

- palette(img): the picture's colours (k-means), split into a main family and an accent family.
- theme_from(img): an Espresso theme (hue, ahue, sat, vivid, hue2 + the real palette) that matches the picture.
- render(id, fx, theme): the picture fitted to the screen, then recoloured and adjusted:
    colour  original | theme (re-hued into the theme, keeping its shading) | duotone (a gradient map in
            the theme's colours) | mono
    dim, blur, sat, vignette   0-100 sliders (sat: 100 = unchanged)
- follow_theme(key): when the current wallpaper is a recoloured artwork, re-render it for a new theme.
Settings live in ~/.config/espresso/artwork.json: {"current": id, "fx": {id: {...}}}.
"""
import colorsys, hashlib, json, os, shutil, sys, threading, urllib.request
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
GALLERY_DIR = os.path.join(SKILL, "assets", "wallpaper", "gallery")
HOME = os.path.expanduser("~")
ARTWORK = os.path.join(HOME, "Pictures", "Wallpapers", "Artwork")
STATE = os.path.join(HOME, ".config", "espresso", "artwork.json")
DEFAULT = {"colour": "original", "dim": 0, "blur": 0, "sat": 100, "vignette": 0}
COLOURS = {"original": ("Original", "The artist's own colours"),
           "theme": ("Theme colours", "Re-hued into your theme, keeping the picture's shading; follows theme switches"),
           "duotone": ("Duotone", "A two-tone poster in your theme's colours"),
           "mono": ("Mono", "Black and white with a hint of your accent")}

def _theme_mod():
    return sys.modules.get("theme")

# ----------------------------------------------------------------- gallery + files
def gallery():
    try:
        return json.load(open(os.path.join(GALLERY_DIR, "gallery.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {"base_url": "", "items": []}

def item(art_id):
    return next((i for i in gallery()["items"] if i["id"] == art_id), None)

def load_state():
    try:
        s = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        s = {}
    s.setdefault("current", None); s.setdefault("fx", {})
    return s

def save_state(s):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(s, open(STATE, "w", encoding="utf-8"), indent=1)

LIMITS = {"dim": (0, 100), "blur": (0, 100), "sat": (0, 200), "vignette": (0, 100)}

def clean_fx(fx):
    """Effects from outside (Studio requests, saved state), clamped to the sliders' ranges."""
    out = dict(DEFAULT)
    for k, v in (fx or {}).items():
        if k == "colour":
            out[k] = v if v in COLOURS else "original"
        elif k in LIMITS:
            try:
                out[k] = max(LIMITS[k][0], min(LIMITS[k][1], int(float(v))))
            except (TypeError, ValueError):
                pass
    return out

def fx_for(art_id, s=None):
    s = s or load_state()
    return {**DEFAULT, **(s["fx"].get(art_id) or {})}

class UnknownPicture(ValueError):
    pass

def need(art_id):
    """The gallery entry, or a clear error (not a crash further down)."""
    it = item(art_id)
    if not it:
        raise UnknownPicture(f"'{art_id}' isn't in the artwork gallery")
    return it

_DL = {}                     # one download per picture at a time (the editor and Set can ask together)
_DL_LOCK = threading.Lock()

def original(art_id, log=print):
    """The 8K original, downloaded once from the artwork release (checked against its known size)."""
    it = need(art_id)
    src = os.path.join(ARTWORK, "originals", it["file"])
    with _DL_LOCK:
        lock = _DL.setdefault(art_id, threading.Lock())
    with lock:
        if os.path.exists(src) and it.get("bytes") and os.path.getsize(src) != it["bytes"]:
            os.remove(src)                    # a cut-off download from an older version
        if not os.path.exists(src):
            os.makedirs(os.path.dirname(src), exist_ok=True)
            log(f"  · Downloading {it['title']} by {it['artist']} ({it['bytes'] / 1e6:.0f} MB)")
            part = f"{src}.{os.getpid()}.{threading.get_ident()}.part"
            req = urllib.request.Request(gallery()["base_url"] + it["file"], headers={"User-Agent": "Espresso"})
            try:
                with urllib.request.urlopen(req, timeout=90) as r, open(part, "wb") as f:
                    shutil.copyfileobj(r, f)
                if it.get("bytes") and os.path.getsize(part) != it["bytes"]:
                    raise OSError("the download was cut off: check your connection and try again")
                os.replace(part, src)
            except Exception as e:
                try: os.remove(part)
                except OSError: pass
                if isinstance(e, OSError) and not isinstance(e, urllib.error.HTTPError) and "cut off" not in str(e):
                    raise OSError(f"couldn't download {it['title']} (are you online?): {e}") from e
                raise
    return src

def tidy_downloads():
    """Leftovers of downloads that never finished."""
    d = os.path.join(ARTWORK, "originals")
    for f in os.listdir(d) if os.path.isdir(d) else []:
        if f.endswith(".part"):
            try: os.remove(os.path.join(d, f))
            except OSError: pass

def look(art_id):
    """What a picture looks like on a 16:9 screen, small: the bundled thumbnail (same centre crop as the
    wallpaper). Palettes and themes come from this, so they're instant and never wait for a download."""
    need(art_id)
    return Image.open(os.path.join(GALLERY_DIR, "thumbs", art_id + ".jpg")).convert("RGB")

def fit(im, w, h):
    """Crop to the w:h shape around the centre, then resize to exactly w x h."""
    iw, ih = im.size
    if iw / ih > w / h:
        cw = round(ih * w / h); im = im.crop(((iw - cw) // 2, 0, (iw - cw) // 2 + cw, ih))
    else:
        ch = round(iw * h / w); im = im.crop((0, (ih - ch) // 2, iw, (ih - ch) // 2 + ch))
    return im.resize((w, h), Image.LANCZOS)

def base(art_id, w, h, log=print):
    """The picture at screen size, before any effect (cached)."""
    p = os.path.join(ARTWORK, "base", f"{art_id}-{w}x{h}.jpg")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        im = Image.open(original(art_id, log))
        if im.format == "JPEG":   # decode the 8K original straight at 1/2 or 1/4 size: ~10x faster, a fraction of the RAM
            k = max(w / im.size[0], h / im.size[1])            # the scale that still covers w x h
            im.draft("RGB", (int(im.size[0] * k) + 1, int(im.size[1] * k) + 1))
        if im.mode not in ("RGB", "RGBA", "L", "LA"):
            im = im.convert("RGBA")
        f = int(min(im.size[0] / w, im.size[1] / h))          # shrink by a whole factor first (fast box filter),
        if f >= 2:                                              # then the fine LANCZOS pass works on far fewer pixels
            im = im.reduce(f)                                   # (before convert: an 8K RGBA copy is ~240 MB)
        im = im.convert("RGB")
        tmp = f"{p}.{threading.get_ident()}.tmp"
        fit(im, w, h).save(tmp, "JPEG", quality=96, subsampling=0)
        os.replace(tmp, p)
    return Image.open(p).convert("RGB")

def preview_base(art_id):
    """A 960 px version for live previews: from the original if it's here, else the bundled thumbnail."""
    p = os.path.join(ARTWORK, "base", f"{art_id}-960x540.jpg")
    if os.path.exists(p):
        return Image.open(p).convert("RGB")
    it = item(art_id)
    if it and os.path.exists(os.path.join(ARTWORK, "originals", it["file"])):
        return base(art_id, 960, 540)
    return Image.open(os.path.join(GALLERY_DIR, "thumbs", art_id + ".jpg")).convert("RGB").resize((960, 540), Image.LANCZOS)

# ----------------------------------------------------------------- colour maths (vectorised)
def rgb_to_hsv(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1); d = mx - mn
    h = np.zeros_like(mx)
    m = d > 1e-6
    rc = np.where(m, (mx - r) / np.where(m, d, 1), 0); gc = np.where(m, (mx - g) / np.where(m, d, 1), 0)
    bc = np.where(m, (mx - b) / np.where(m, d, 1), 0)
    h = np.where(r == mx, bc - gc, np.where(g == mx, 2 + rc - bc, 4 + gc - rc))
    h = np.where(m, (h / 6) % 1, 0)
    s = np.where(mx > 1e-6, d / np.where(mx > 1e-6, mx, 1), 0)
    return np.stack([h, s, mx], -1)

def hsv_to_rgb(a):
    h, s, v = a[..., 0], a[..., 1], a[..., 2]
    i = np.floor(h * 6).astype(int) % 6; f = h * 6 - np.floor(h * 6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    sel = [i == k for k in range(6)]
    r = np.select(sel, [v, q, p, p, t, v]); g = np.select(sel, [t, v, v, q, p, p]); b = np.select(sel, [p, p, t, v, v, q])
    return np.stack([r, g, b], -1)

def luma(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722

def _hex(c):
    return "%02X%02X%02X" % tuple(int(round(max(0, min(255, x)))) for x in c)

def _hue_dist(a, b):
    return abs((a - b + 180) % 360 - 180)

# ----------------------------------------------------------------- palette + theme from a picture
def palette(img, k=9):
    """k-means colours, heaviest first: [(rgb 0-255, weight, (h deg, l, s))]."""
    a = np.asarray(img.convert("RGB").resize((72, 72), Image.BILINEAR), np.float32).reshape(-1, 3)
    rng = np.random.default_rng(7)
    c = a[rng.choice(len(a), k, replace=False)]
    for _ in range(14):
        lab = ((a[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        c = np.array([a[lab == j].mean(0) if (lab == j).any() else c[j] for j in range(k)])
    w = np.bincount(lab, minlength=k) / len(a)
    out = []
    for j in np.argsort(-w):
        rgb = [float(x) for x in c[j]]
        h, l, s = colorsys.rgb_to_hls(*(x / 255 for x in rgb))
        out.append((rgb, float(w[j]), (h * 360, l, s)))
    return out

def theme_from(img, title="From a picture"):
    """An Espresso theme in the picture's colours: surface hue from its dark tones, accent from its most
    striking colour, saturation from how colourful it is, plus the real palette for generated wallpapers."""
    pal = palette(img)
    colourful = [p for p in pal if p[2][2] > 0.18 and 0.08 < p[2][1] < 0.92]
    if sum(p[1] for p in colourful) < 0.12:          # an almost colourless picture: a neutral theme
        return {"title": title, "emoji": "", "hue": 215, "sat": 0.1, "vivid": 0.0, "wall": "topo",
                "blurb": "neutral, like the picture", "pal": [_hex(p[0]) for p in sorted(pal, key=lambda p: p[2][1])]}
    darks = [p for p in colourful if p[2][1] < 0.45] or colourful
    surf = max(darks, key=lambda p: p[1] * (0.4 + p[2][2]))
    acc = max(colourful, key=lambda p: (p[1] ** 0.5) * p[2][2] * (1.0 if 0.3 < p[2][1] < 0.82 else 0.5)
              * (1.9 if _hue_dist(p[2][0], surf[2][0]) > 40 and p[2][2] > 0.3 else 1.0))
    avg_s = sum(p[1] * p[2][2] for p in colourful) / sum(p[1] for p in colourful)
    t = {"title": title, "emoji": "", "hue": round(surf[2][0]) % 360,
         "sat": round(min(1.15, max(0.45, avg_s * 1.7)), 2), "vivid": round(min(0.9, max(0.55, acc[2][2] * 1.05)), 2),
         "wall": "dunes", "blurb": "colours taken from the picture"}
    if _hue_dist(acc[2][0], surf[2][0]) > 28:
        t["ahue"] = round(acc[2][0]) % 360
    t["hue2"] = round(acc[2][0]) % 360
    fam = lambda p: _hue_dist(p[2][0], acc[2][0]) < _hue_dist(p[2][0], surf[2][0])
    t["pal"] = [_hex(p[0]) for p in sorted([p for p in pal if not fam(p)] or pal, key=lambda p: p[2][1])]
    t["pal2"] = [_hex(p[0]) for p in sorted([p for p in pal if fam(p)] or pal, key=lambda p: p[2][1])]
    return t

def theme_variants(img, title="From a picture"):
    """Several themes from one picture: [(name, note, theme)]. The first is theme_from()'s pick; the rest
    swap roles, use the picture's other colours, or turn the intensity up or down."""
    base = theme_from(img, title)
    if "hue2" not in base:                              # a colourless picture: one neutral theme and a warm one
        return [("Signature", "neutral, like the picture", base),
                ("Warm", "the picture with a coffee warmth", {**base, "hue": 28, "sat": 0.35, "vivid": 0.2})]
    surf, acc = base["hue"], base["hue2"]
    one = {k: v for k, v in base.items() if k != "ahue"}
    out = [("Signature", "the picture's darks with its boldest colour", base)]
    if _hue_dist(surf, acc) > 28:
        out.append(("Flipped", "its boldest colour as the background", {**base, "hue": acc, "ahue": surf,
                    "pal": base.get("pal2", []), "pal2": base.get("pal", [])}))
    seen = [surf, acc]                                    # the picture's other colours, strongest first
    for rgb, w, (h, l, s) in sorted(palette(img), key=lambda p: -(p[1] ** 0.5) * p[2][2]):
        if s > 0.25 and 0.12 < l < 0.88 and w > 0.02 and all(_hue_dist(h, x) > 30 for x in seen):
            seen.append(h)
            out.append(("Third colour" if len(seen) == 3 else "Fourth colour", "another colour from the picture as the accent",
                        {**base, "ahue": round(h) % 360, "hue2": round(h) % 360}))
            if len(seen) == 4:
                break
    if "ahue" in base:
        out.append(("One colour", "just the picture's main tone", one))
    elif len(seen) == 2:                                  # a one-colour picture: offer an accent that sets it off
        out.append(("Contrast", "a complementary accent against the picture's tone",
                    {**base, "ahue": round(surf + 180) % 360, "hue2": round(surf + 180) % 360}))
        out.append(("Neighbour", "an accent one step round the colour wheel",
                    {**base, "ahue": round(acc + 45) % 360, "hue2": round(acc + 45) % 360}))
    out.append(("Soft", "the same colours, calmer", {**base, "sat": round(max(0.3, base["sat"] * 0.6), 2), "vivid": 0.3}))
    out.append(("Electric", "the same colours, turned up", {**base, "sat": round(min(1.25, base["sat"] * 1.3), 2), "vivid": 0.95}))
    return out

# ----------------------------------------------------------------- recolouring
_PAL = {}

def palette_theme(art_id):
    """The colours a picture gives a generated wallpaper (from its bundled thumbnail; cached)."""
    if art_id not in _PAL:
        _PAL[art_id] = theme_from(Image.open(os.path.join(GALLERY_DIR, "thumbs", art_id + ".jpg")).convert("RGB"))
    return _PAL[art_id]

def with_palette(theme, art_id):
    """`theme`, but painting generated wallpapers in a picture's palette ('dunes|pal:<id>')."""
    t = palette_theme(art_id)
    return {**theme, **{k: t[k] for k in ("pal", "pal2", "hue2") if k in t}}

def theme_ramp(theme):
    """The theme's colours from darkest to lightest (what Espresso's own UI uses)."""
    tm = _theme_mod()
    T = tm.Tint(theme) if tm else None
    shades = ["0B0806", "1A120E", "4E3424", "7A5238", "A47B55", "C8A27A", "E6CBA8", "F6EDE2"]
    rgb = lambda h: [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return np.array([rgb(T.hex6(s) if T else s) for s in shades], np.float32) / 255

def gradient_map(lum, ramp):
    x = np.linspace(0, 1, len(ramp))
    return np.stack([np.interp(lum, x, ramp[:, i]) for i in range(3)], -1)

def recolour(a, mode, theme, src_pal=None):
    """a: float RGB 0-1. Returns recoloured float RGB."""
    if mode == "original" or theme is None:
        return a
    if mode in ("duotone", "mono"):
        lum = luma(a)
        lum = np.clip((lum - np.percentile(lum, 1)) / max(1e-3, np.percentile(lum, 99) - np.percentile(lum, 1)), 0, 1)
        if mode == "mono":
            ramp = theme_ramp(theme)
            tint = ramp[5] - ramp[5].mean()
            g = lum[..., None] * np.ones(3)
            return np.clip(g + tint * 0.18 * (1 - np.abs(lum - 0.5) * 2)[..., None], 0, 1)
        return gradient_map(lum, theme_ramp(theme))
    # "theme": rotate the picture's hues so its own main/accent colours land on the theme's
    hsv = rgb_to_hsv(a)
    src = src_pal or palette(Image.fromarray((a * 255).astype(np.uint8)))
    ref = theme_from_palette(src)
    th_h = theme.get("hue") if theme.get("hue") is not None else 28
    th_a = theme.get("ahue", th_h)
    s0, a0 = ref["hue"], ref.get("ahue")
    h = hsv[..., 0] * 360
    if a0 is not None and _hue_dist(a0, s0) >= 20 and _hue_dist(th_a, th_h) < 20:
        # a one-colour theme: keep the picture's two families, but as close neighbours of the theme's colour
        d = (a0 - s0 + 180) % 360 - 180
        th_a = th_h + max(-40, min(40, d))
    if a0 is None or _hue_dist(a0, s0) < 20:
        hsv[..., 0] = ((h + th_h - s0) % 360) / 360      # one colour family: a plain rotation keeps every relationship
    else:
        hsv[..., 0] = hue_warp(h, s0, a0, th_h, th_a) / 360
    hsv[..., 1] = np.clip(hsv[..., 1] * min(1.25, max(0.6, theme.get("sat", 1.0))), 0, 1)
    return hsv_to_rgb(hsv)

def hue_warp(h, s0, a0, ts, ta):
    """Bend the colour wheel so hue s0 lands on ts and a0 on ta, stretching the two arcs between them evenly.
    Continuous everywhere, so edges never break into fringes. Mirrors the wheel when that bends it less."""
    L1 = (a0 - s0) % 360; L2 = 360 - L1
    best = None
    for sign in (1, -1):                       # 1: keep the wheel's direction, -1: mirror it
        M1 = ((ta - ts) * sign) % 360; M2 = 360 - M1
        if min(M1, M2) < 1:
            continue
        cost = max(abs(np.log(M1 / L1)), abs(np.log(M2 / L2)))
        if best is None or cost < best[0]:
            best = (cost, sign, M1, M2)
    if best is None:
        return (h + ts - s0) % 360
    _, sign, M1, M2 = best
    d = (h - s0) % 360
    out = np.where(d <= L1, d / L1 * M1, M1 + (d - L1) / L2 * M2)
    return (ts + sign * out) % 360

def theme_from_palette(pal):
    """theme_from() for an already extracted palette (hue/ahue only)."""
    colourful = [p for p in pal if p[2][2] > 0.18 and 0.08 < p[2][1] < 0.92] or pal
    darks = [p for p in colourful if p[2][1] < 0.45] or colourful
    surf = max(darks, key=lambda p: p[1] * (0.4 + p[2][2]))
    acc = max(colourful, key=lambda p: (p[1] ** 0.5) * p[2][2] * (1.0 if 0.3 < p[2][1] < 0.82 else 0.5)
              * (1.9 if _hue_dist(p[2][0], surf[2][0]) > 40 and p[2][2] > 0.3 else 1.0))
    r = {"hue": surf[2][0]}
    if _hue_dist(acc[2][0], surf[2][0]) > 28:
        r["ahue"] = acc[2][0]
    return r

def adjust(a, fx, w):
    s = fx.get("sat", 100) / 100
    if abs(s - 1) > 0.01:
        g = luma(a)[..., None]
        a = np.clip(g + (a - g) * s, 0, 1)
    v = fx.get("vignette", 0) / 100
    if v:
        h_, w_ = a.shape[:2]
        y, x = np.ogrid[-1:1:h_ * 1j, -1:1:w_ * 1j]
        r = np.sqrt((x * 0.85) ** 2 + y ** 2)
        a = a * (1 - v * 0.75 * np.clip((r - 0.45) / 0.9, 0, 1) ** 1.6)[..., None]
    d = fx.get("dim", 0) / 100
    if d:
        a = a * (1 - d * 0.7)
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    b = fx.get("blur", 0) / 100
    if b:
        im = im.filter(ImageFilter.GaussianBlur(b * 40 * w / 1920))
    return im

def apply(img, fx, theme):
    a = np.asarray(img, np.float32) / 255
    a = recolour(a, fx.get("colour", "original"), theme)
    return adjust(a, fx, img.size[0])

def fx_key(fx, theme):
    t = {k: theme.get(k) for k in ("hue", "ahue", "sat", "vivid")} if fx.get("colour", "original") != "original" and theme else {}
    return hashlib.md5(json.dumps([fx, t], sort_keys=True).encode()).hexdigest()[:10]

def render(art_id, fx, theme, w, h, log=print):
    """The finished wallpaper file for this picture, effects and theme (cached)."""
    fx = clean_fx(fx)
    out = os.path.join(ARTWORK, f"{art_id}-{w}x{h}-{fx_key(fx, theme)}.jpg")
    if not os.path.exists(out):
        im = base(art_id, w, h, log)
        if fx != DEFAULT:
            im = apply(im, fx, theme)
        tmp = f"{out}.{threading.get_ident()}.tmp"
        im.save(tmp, "JPEG", quality=95, subsampling=0)
        os.replace(tmp, out)
        olds = sorted((p for p in (os.path.join(ARTWORK, f) for f in os.listdir(ARTWORK)
                                   if f.startswith(art_id + "-") and f.endswith(".jpg"))
                       if p != out and os.path.isfile(p)), key=os.path.getmtime, reverse=True)
        for p in olds[3:]:                       # keep the last few renders (lock screen / other screens may use one)
            try: os.remove(p)
            except OSError: pass
    return out

def follow_theme(key):
    """The current wallpaper is a recoloured artwork: render it for theme `key`. None when it isn't."""
    tm = _theme_mod()
    s = load_state()
    cur = s.get("current")
    if not cur or not item(cur) or not tm or not tm.current_style().startswith("custom:") or "\\Artwork\\" not in tm.current_style():
        return None
    fx = fx_for(cur, s)
    if fx["colour"] == "original":
        return None                           # nothing about it depends on the theme
    w, h = tm.screen_size()
    return render(cur, fx, tm.THEMES[key], w, h)
