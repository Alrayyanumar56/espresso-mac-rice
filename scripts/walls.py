"""Espresso wallpaper engine: original, generated wallpapers at any size (thumbnail -> screen -> 8K).

Every style is drawn from the current theme's palette, so one style looks native in every theme.
render(theme_key, style, w, h) returns a PIL image; save_for(...) caches it under Pictures\\Wallpapers.
All artwork is generated here (no downloaded images), so it can be shared freely.
"""
import colorsys, os
import numpy as np
from PIL import Image, ImageFilter

# style id -> (title, one-line description)
STYLES = {
    "mesh":    ("Mesh",     "Soft colour fields that melt into each other"),
    "silk":    ("Silk",     "Flowing satin folds catching the light"),
    "dunes":   ("Dunes",    "Layered hills fading into haze"),
    "glass":   ("Glass",    "Frosted shapes behind a pane of glass"),
    "horizon": ("Horizon",  "A low sun over quiet ridgelines"),
    "topo":    ("Contour",  "Topographic lines over a deep field"),
    "nebula":  ("Nebula",   "Drifting clouds of light and faint stars"),
    "ribbons": ("Ribbons",  "Folded bands of colour, lit from within"),
    "orbit":   ("Orbit",    "A glowing planet edge rising from the dark"),
    "grain":   ("Paper",    "A calm gradient with film grain"),
}

# ----------------------------------------------------------------- palette
BASE = {"deep": "120C09", "panel": "1A120E", "line": "3B271B", "coffee": "6F4E37", "caramel": "A47B55",
        "latte": "C8A27A", "cream": "EADBC8", "roast": "4E3424"}

def _hex(h):
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)

def _shift(rgb, hue, sat=1.0):
    """Re-tint a coffee colour to another hue, keeping its lightness (same maths as theme.Tint)."""
    if hue is None:
        return rgb
    h, l, s = colorsys.rgb_to_hls(*(rgb / 255))
    h = ((hue + (h * 360 - 28)) % 360) / 360
    return np.array(colorsys.hls_to_rgb(h, l, min(1, s * sat)), np.float32) * 255

def palette(theme):
    """Main colours from the theme hue, plus a second hue ('hue2') for depth in multi-colour styles."""
    hue, sat = theme.get("hue"), theme.get("sat", 1.0)
    hue2 = theme.get("hue2", (hue + 38) % 360 if hue is not None else 352)
    sat2 = theme.get("sat2", max(sat, 0.7))
    p = {k: _shift(_hex(v), hue, sat) for k, v in BASE.items()}
    p.update({k + "2": _shift(_hex(v), hue2, sat2) for k, v in BASE.items()})
    for k in ("coffee", "caramel", "latte", "coffee2", "caramel2", "latte2"):   # wallpapers want a little more colour
        h_, l_, s_ = colorsys.rgb_to_hls(*(p[k] / 255))
        p[k] = np.array(colorsys.hls_to_rgb(h_, l_, min(1, s_ * 1.3)), np.float32) * 255
    return p

# ----------------------------------------------------------------- helpers
def _grid(w, h):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    return x / w, y / h

def _noise(w, h, scale, seed, octaves=4):
    """Smooth fractal noise in [0, 1]: random grids upscaled with bicubic filtering."""
    rng = np.random.default_rng(seed)
    out, amp, tot = np.zeros((h, w), np.float32), 1.0, 0.0
    for o in range(octaves):
        gw, gh = max(2, int(scale * (2 ** o) * w / max(w, h)) + 2), max(2, int(scale * (2 ** o) * h / max(w, h)) + 2)
        g = Image.fromarray(rng.random((gh, gw)).astype(np.float32), mode="F")   # float: no 8-bit steps
        out += np.asarray(g.resize((w, h), Image.BICUBIC), np.float32) * amp
        tot += amp; amp *= 0.5
    return out / tot

def _blend(img, col, m):
    m = np.clip(m, 0, 1)[..., None]
    return img * (1 - m) + col * m

def _soft(arr, w, h, blur):
    """Smooth a small render and scale it up: very smooth gradients, fast at any output size."""
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(im.resize((w, h), Image.LANCZOS), np.float32)

def _finish(arr, w, h, grain=2.2, vignette=0.28, seed=3):
    u, v = _grid(w, h)
    if vignette:
        arr = arr * (1 - vignette * (((u - 0.5) * 1.15) ** 2 + ((v - 0.5) * 1.35) ** 2))[..., None]
    if grain:
        arr = arr + np.random.default_rng(seed).normal(0, grain, (h, w))[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

# ----------------------------------------------------------------- styles
def mesh(p, w, h):
    sw, sh = max(96, w // 8), max(54, h // 8)
    u, v = _grid(sw, sh)
    n = _noise(sw, sh, 1.8, 11, 3)
    img = _blend(np.zeros((sh, sw, 3), np.float32) + p["deep"], p["roast2"], v * 0.6)
    pts = [(0.10, 0.85, 0.42, p["caramel"], 0.95), (0.80, 0.20, 0.40, p["coffee2"], 0.95), (0.60, 0.90, 0.36, p["latte"], 0.9),
           (0.35, 0.35, 0.30, p["coffee"], 0.85), (0.95, 0.75, 0.32, p["caramel2"], 0.9), (0.52, 0.55, 0.20, p["latte2"], 0.6)]
    for cx, cy, r, col, k in pts:
        d = ((u - cx + (n - .5) * .3) ** 2 + ((v - cy + (n - .5) * .25) * 1.15) ** 2) / r ** 2
        img = _blend(img, col, np.exp(-d * 1.8) * k)
    return _finish(_soft(img, w, h, 3), w, h, vignette=0.18)

def silk(p, w, h):
    sw, sh = max(400, w // 2), max(225, h // 2)
    u, v = _grid(sw, sh)
    asp = sw / sh
    n, n2 = _noise(sw, sh, 1.1, 5, 2), _noise(sw, sh, 0.8, 13, 2)
    t_ = (u * asp * 0.8 + v * 0.6)                                  # folds run diagonally
    hgt = np.sin(t_ * 3.2 * np.pi + n * 5.0 + v * 2.0) * (0.55 + 0.45 * n2)
    gy, gx = np.gradient(hgt * sh * 0.055)
    nz = 1 / np.sqrt(gx ** 2 + gy ** 2 + 1)
    diff = np.clip((gx * 0.6 + gy * 0.5 + 0.55) * nz, 0, 1)
    spec = np.clip(diff, 0, 1) ** 26
    img = np.zeros((sh, sw, 3), np.float32) + p["deep"]
    img = _blend(img, p["roast2"], diff ** 0.8 * 0.8)
    img = _blend(img, p["coffee2"], np.clip(diff - 0.35, 0, 1) * 1.5)
    img = _blend(img, p["latte"], np.clip(diff - 0.72, 0, 1) * 2.6)
    img = img + spec[..., None] * p["cream"] * 0.45
    return _finish(_soft(img, w, h, 0), w, h, vignette=0.32)

def dunes(p, w, h):
    u, v = _grid(w, h)
    sky = np.clip(v / 0.65, 0, 1)
    img = _blend(np.zeros((h, w, 3), np.float32) + p["deep"], p["roast2"], sky * 0.55)
    cols = [p["roast"], p["coffee2"], p["coffee"], p["caramel"], p["latte"], p["caramel2"], p["cream"]]
    for i, col in enumerate(cols):
        base = 0.42 + i * 0.085
        ph, fr = i * 1.7, 1.1 + i * 0.35
        y = base + 0.05 * np.sin(u * np.pi * fr + ph) + 0.025 * np.sin(u * np.pi * fr * 2.7 + ph * 2)
        edge = np.clip((v - y) * h / 2.0, 0, 1)                     # anti-aliased ridge
        shade = np.clip(1 - (v - y) * 2.2, 0.55, 1)                  # lit crest, darker valley
        haze = 1 - i / len(cols)
        layer = col * shade[..., None]
        layer = layer * (1 - haze * 0.35) + p["latte2"] * haze * 0.35
        img = _blend(img, layer, edge)
    return _finish(img, w, h, vignette=0.32)

def glass(p, w, h):
    sw, sh = max(96, w // 6), max(54, h // 6)
    u, v = _grid(sw, sh)
    img = _blend(np.zeros((sh, sw, 3), np.float32) + p["deep"], p["roast2"], v * 0.7)
    rng = np.random.default_rng(21)
    cols = [p["caramel"], p["coffee2"], p["latte"], p["caramel2"], p["coffee"], p["latte2"]]
    for i in range(8):
        cx, cy, r = rng.uniform(0.05, 0.95), rng.uniform(0.1, 0.95), rng.uniform(0.14, 0.32)
        d = np.sqrt((u - cx) ** 2 + ((v - cy) * sh / sw * 1.78) ** 2)
        img = _blend(img, cols[i % len(cols)], np.clip((r - d) / r * 2.5, 0, 1) * 0.95)
    img = _soft(img, w, h, 9)
    U, V = _grid(w, h)
    streak = np.exp(-(((U - V * 0.6 - 0.25) / 0.05) ** 2)) * 0.12 + np.exp(-(((U - V * 0.6 - 0.62) / 0.025) ** 2)) * 0.08
    img = img * 0.9 + streak[..., None] * 255 + 10
    return _finish(img, w, h, grain=3.4, vignette=0.22)

def horizon(p, w, h):
    u, v = _grid(w, h)
    img = _blend(np.zeros((h, w, 3), np.float32) + p["deep"], p["coffee2"], np.clip((v - 0.15) / 0.55, 0, 1) ** 1.6)
    img = _blend(img, p["latte"], np.clip((v - 0.48) / 0.18, 0, 1) * 0.55)
    asp = w / h
    d = np.sqrt(((u - 0.5) * asp) ** 2 + (v - 0.6) ** 2)
    img = _blend(img, p["cream"], np.clip((0.085 - d) * h / 3, 0, 1))
    img = _blend(img, p["latte"], np.exp(-(d / 0.22) ** 2) * 0.45)
    for i, col in enumerate([p["roast2"], p["roast"], p["panel"], p["deep"]]):
        base = 0.62 + i * 0.09
        n = _noise(w, 1, 6 + i * 3, 40 + i, 4)[0]
        y = base - (n - 0.5) * (0.16 - i * 0.025)
        img = _blend(img, col, np.clip((v - y[None, :]) * h / 1.5, 0, 1))
    return _finish(img, w, h, vignette=0.25)

def topo(p, w, h):
    sw, sh = max(160, w // 5), max(90, h // 5)
    f = _noise(sw, sh, 2.5, 9, 4)
    F = np.asarray(Image.fromarray((f * 65535).astype(np.uint16)).resize((w, h), Image.BICUBIC), np.float32) / 65535 \
        if False else np.asarray(Image.fromarray(f).resize((w, h), Image.BICUBIC), np.float32)
    u, v = _grid(w, h)
    img = _blend(np.zeros((h, w, 3), np.float32) + p["deep"], p["roast"], np.clip(F * 1.2 - 0.2, 0, 1) * 0.6)
    k = F * 28
    dist = np.abs(k - np.round(k))
    width = np.maximum(np.abs(np.gradient(k, axis=1)) + np.abs(np.gradient(k, axis=0)), 1e-4) * 1.1
    line = np.clip(1 - dist / width, 0, 1)
    major = (np.round(k) % 5 == 0)
    img = _blend(img, p["latte"], line * np.where(major, 0.55, 0.22))
    glow = np.exp(-(((u - 0.72) / 0.35) ** 2 + ((v - 0.35) / 0.4) ** 2))
    img = _blend(img, p["coffee2"], glow * 0.35)
    return _finish(img, w, h, grain=1.6)

def nebula(p, w, h):
    sw, sh = max(200, w // 3), max(112, h // 3)
    u, v = _grid(sw, sh)
    n1, n2 = _noise(sw, sh, 3, 2, 5), _noise(sw, sh, 2, 8, 5)
    band = np.exp(-(((v - 0.52 - (u - 0.5) * 0.45) / 0.33) ** 2))
    img = np.zeros((sh, sw, 3), np.float32) + p["deep"] * 0.75
    img = _blend(img, p["coffee2"], np.clip(n1 * band * 2.2 - 0.3, 0, 1))
    img = _blend(img, p["caramel"], np.clip(n2 * band * 2.4 - 0.75, 0, 1))
    img = _blend(img, p["latte2"], np.clip(n1 * n2 * band * 3.6 - 1.0, 0, 1) * 0.9)
    img = _blend(img, p["cream"], np.clip(n1 * n2 * band * 4.5 - 1.7, 0, 1))
    img = _soft(img, w, h, 2)
    rng = np.random.default_rng(77)
    stars = rng.random((h, w)) > 0.9992
    img[stars] = np.maximum(img[stars], 190 + rng.random((stars.sum(), 1)) * 65)
    return _finish(img, w, h, grain=1.4, vignette=0.35)

def ribbons(p, w, h):
    sw, sh = max(480, w // 2), max(270, h // 2)
    u, v = _grid(sw, sh)
    img = np.zeros((sh, sw, 3), np.float32) + p["deep"]
    cols = [p["roast2"], p["coffee"], p["coffee2"], p["caramel"], p["latte"], p["caramel2"]]
    for i, col in enumerate(cols):
        c = 0.35 + i * 0.07 + 0.12 * np.sin(u * np.pi * 1.3 + i * 0.6) + 0.05 * np.sin(u * np.pi * 3.1 + i)
        d = (v - c) / (0.045 + 0.012 * np.sin(u * 5 + i))
        m = np.clip(1 - np.abs(d), 0, 1)
        sheen = np.clip(1 - np.abs(d - 0.35) * 2.5, 0, 1) ** 2
        img = _blend(img, col * (0.75 + 0.35 * sheen[..., None]), m ** 0.6 * 0.92)
    return _finish(_soft(img, w, h, 1), w, h, vignette=0.3)

def orbit(p, w, h):
    u, v = _grid(w, h)
    asp = w / h
    d = np.sqrt(((u - 0.62) * asp) ** 2 + (v - 1.55) ** 2)
    R = 1.08
    img = np.zeros((h, w, 3), np.float32) + p["deep"] * 0.7
    atmo = np.exp(-np.clip(d - R, 0, None) / 0.07)
    img = _blend(img, p["coffee2"], atmo * 0.75)
    img = _blend(img, p["latte"], np.exp(-np.abs(d - R) / 0.012) * 0.9)
    planet = np.clip((R - d) * h / 2, 0, 1)
    surf = _blend(np.zeros((h, w, 3), np.float32) + p["panel"], p["roast"], np.exp(-np.clip(R - d, 0, None) / 0.05) * 0.8)
    img = _blend(img, surf, planet)
    rng = np.random.default_rng(5)
    stars = (rng.random((h, w)) > 0.9994) & (planet < 0.5)
    img[stars] = 170 + rng.random((stars.sum(), 1)) * 70
    return _finish(img, w, h, grain=1.5, vignette=0.2)

def grain_style(p, w, h):
    u, v = _grid(w, h)
    t = np.clip(u * 0.4 + v * 0.6, 0, 1)
    img = _blend(np.zeros((h, w, 3), np.float32) + p["panel"], p["coffee2"], t ** 1.8 * 0.7)
    img = _blend(img, p["latte"], np.exp(-(((u - 0.85) / 0.3) ** 2 + ((v - 0.95) / 0.3) ** 2)) * 0.4)
    return _finish(img, w, h, grain=5.0, vignette=0.15)

FUNCS = {"mesh": mesh, "silk": silk, "dunes": dunes, "glass": glass, "horizon": horizon, "topo": topo,
         "nebula": nebula, "ribbons": ribbons, "orbit": orbit, "grain": grain_style}

def render(theme, style, w, h):
    return FUNCS[style](palette(theme), int(w), int(h))

def path_for(key, style, w, h):
    return os.path.join(os.path.expanduser("~"), "Pictures", "Wallpapers", "Espresso", f"{key}-{style}-{w}x{h}.jpg")

def save_for(key, theme, style, w, h):
    out = path_for(key, style, w, h)
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        render(theme, style, w, h).save(out, quality=95, subsampling=0)
    return out
