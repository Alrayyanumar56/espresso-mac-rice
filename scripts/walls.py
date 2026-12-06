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
    "bloom":   ("Bloom",    "Soft petals opening, lit from inside"),
    "prism":   ("Prism",    "Low-poly facets catching the light"),
    "rain":    ("Rain",     "Blurred city lights through a wet window"),
    "flow":    ("Flow",     "Fine lines bending through a quiet field"),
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

def _lramp(hexes):
    """A palette as a lightness ramp [(l, rgb)], stretched to reach near-black and near-white in its own hue."""
    cols = sorted(((colorsys.rgb_to_hls(*(_hex(h) / 255))[1], _hex(h)) for h in hexes), key=lambda c: c[0])
    lo_h, _, lo_s = colorsys.rgb_to_hls(*(cols[0][1] / 255)); hi_h, _, hi_s = colorsys.rgb_to_hls(*(cols[-1][1] / 255))
    if cols[0][0] > 0.06:
        cols.insert(0, (0.05, np.array(colorsys.hls_to_rgb(lo_h, 0.05, min(1, lo_s)), np.float32) * 255))
    if cols[-1][0] < 0.9:
        cols.append((0.92, np.array(colorsys.hls_to_rgb(hi_h, 0.92, min(1, hi_s * 0.6)), np.float32) * 255))
    return cols

def _at(ramp, l):
    for (l0, c0), (l1, c1) in zip(ramp, ramp[1:]):
        if l <= l1:
            t = 0 if l1 == l0 else max(0.0, (l - l0) / (l1 - l0))
            return c0 + (c1 - c0) * t
    return ramp[-1][1]

def palette(theme):
    """Main colours from the theme hue, plus a second hue ('hue2') for depth in multi-colour styles.
    A theme taken from a picture carries that picture's real colours ('pal', 'pal2'): each role is then
    picked from them at the same lightness, so generated wallpapers get the artwork's own palette."""
    if theme.get("pal"):
        r1, r2 = _lramp(theme["pal"]), _lramp(theme.get("pal2") or theme["pal"])
        light = {k: colorsys.rgb_to_hls(*(_hex(v) / 255))[1] for k, v in BASE.items()}
        p = {k: _at(r1, l) for k, l in light.items()}
        p.update({k + "2": _at(r2, l) for k, l in light.items()})
        return p
    hue, sat = theme.get("hue"), theme.get("sat", 1.0)
    hue2 = theme.get("hue2", (hue - 32) % 360 if hue is not None else 352)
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

def bloom(p, w, h):
    """Soft petals opening from a point, lit from inside (a nod to big floral bloom wallpapers)."""
    sw, sh = max(400, w // 2), max(225, h // 2)
    u, v = _grid(sw, sh)
    asp = sw / sh
    x, y = (u - 0.64) * asp, v - 0.78
    r, a = np.sqrt(x ** 2 + y ** 2), np.arctan2(y, x)
    img = np.zeros((sh, sw, 3), np.float32) + p["deep"]
    for k, (n, rot, col, size) in enumerate([(6, 0.0, p["roast2"], 0.95), (6, 0.52, p["coffee2"], 0.80),
                                               (6, 0.26, p["coffee"], 0.64), (6, 0.78, p["caramel"], 0.48), (6, 0.13, p["latte"], 0.32)]):
        petal = size * (0.55 + 0.45 * np.abs(np.cos((a + rot) * n / 2)) ** 0.6)
        m = np.clip((petal - r) / 0.012, 0, 1)
        shade = np.clip(0.55 + 0.6 * (r / petal), 0, 1.15)
        img = _blend(img, col * shade[..., None], m * 0.78)
    img = _blend(img, p["cream"], np.exp(-(r / 0.09) ** 2) * 0.75)
    return _finish(_soft(img, w, h, 5), w, h, vignette=0.38)

def prism(p, w, h):
    """Low-poly facets, each catching the light a little differently."""
    from PIL import ImageDraw
    rng = np.random.default_rng(31)
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    cols, rows = 14, 8
    pts = [[(c / cols * w + (rng.uniform(-.35, .35) * w / cols if 0 < c < cols else 0),
             r / rows * h + (rng.uniform(-.35, .35) * h / rows if 0 < r < rows else 0)) for c in range(cols + 1)] for r in range(rows + 1)]
    ramp = [p["deep"], p["roast"], p["roast2"], p["coffee"], p["coffee2"], p["caramel"]]
    for r in range(rows):
        for c in range(cols):
            a, b, cc, dd = pts[r][c], pts[r][c + 1], pts[r + 1][c + 1], pts[r + 1][c]
            for tri in ((a, b, cc), (a, cc, dd)):
                cx, cy = sum(q[0] for q in tri) / 3 / w, sum(q[1] for q in tri) / 3 / h
                light = np.clip(0.15 + 0.85 * np.exp(-(((cx - 0.75) / 0.45) ** 2 + ((cy - 0.25) / 0.6) ** 2)) + rng.uniform(-.08, .08), 0, 0.999)
                i = light * (len(ramp) - 1); lo = int(i); f = i - lo
                col = ramp[lo] * (1 - f) + ramp[min(lo + 1, len(ramp) - 1)] * f
                d.polygon(tri, fill=tuple(int(x) for x in col))
    return _finish(np.asarray(im, np.float32), w, h, grain=2.0, vignette=0.3)

def rain(p, w, h):
    """Out-of-focus city lights on a rainy window."""
    sw, sh = max(320, w // 4), max(180, h // 4)
    u, v = _grid(sw, sh)
    img = _blend(np.zeros((sh, sw, 3), np.float32) + p["deep"], p["roast2"], v ** 1.5 * 0.7)
    rng = np.random.default_rng(12)
    cols = [p["caramel"], p["latte"], p["coffee2"], p["caramel2"], p["latte2"]]
    for i in range(70):
        cx, cy, rr = rng.uniform(0, 1), rng.uniform(0.25, 1.0), rng.uniform(0.01, 0.05)
        d = np.sqrt((u - cx) ** 2 + ((v - cy) * sh / sw * 1.78) ** 2)
        disc = np.clip((rr - d) / (rr * 0.18), 0, 1) * rng.uniform(0.25, 0.75)
        img = _blend(img, cols[i % len(cols)], disc)
    img = _soft(img, w, h, 1.5)
    U, V = _grid(w, h)
    streaks = (_noise(w, 1, 90, 3, 1)[0][None, :] > 0.62) * np.clip(np.sin(V * 40 + _noise(w, 1, 30, 4, 1)[0][None, :] * 20) - 0.7, 0, 1)
    img = img + streaks[..., None] * 25
    return _finish(img, w, h, grain=2.4, vignette=0.3)

def flow(p, w, h):
    """Hundreds of fine lines bending through a quiet field."""
    sw, sh = w, h
    u, v = _grid(sw, sh)
    n = _noise(sw, sh, 1.3, 17, 3)
    f = (v + n * 0.35 + np.sin(u * 3.1) * 0.06) * 36
    width = np.maximum(np.abs(np.gradient(f, axis=0)) * 1.2, 0.04)
    line = np.clip(1 - np.abs(f - np.round(f)) / width, 0, 1)
    glow = np.exp(-(((u - 0.3) / 0.5) ** 2 + ((v - 0.6) / 0.35) ** 2))
    img = _blend(np.zeros((sh, sw, 3), np.float32) + p["deep"], p["roast"], glow * 0.6)
    img = _blend(img, p["latte"], line * (0.15 + 0.6 * glow))
    img = _blend(img, p["coffee2"], line * (1 - glow) * 0.25)
    return _finish(_soft(img, w, h, 0), w, h, grain=1.6)

# ----------------------------------------------------------------- premium collection (v2.2)
def _sample(f, x, y):
    """Bilinear lookup of field f at fractional pixel coords (x, y), clamped at the edges."""
    h, w = f.shape
    x = np.clip(x, 0, w - 1.001); y = np.clip(y, 0, h - 1.001)
    x0, y0 = x.astype(np.int32), y.astype(np.int32)
    fx, fy = x - x0, y - y0
    a, b = f[y0, x0], f[y0, x0 + 1]
    c, d = f[y0 + 1, x0], f[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy

def _warped(sw, sh, scale, seed, amt, octaves=4):
    """Domain-warped noise: noise sampled through two other noise fields (marble, smoke)."""
    base = _noise(sw, sh, scale, seed, octaves)
    qx, qy = _noise(sw, sh, scale * 0.7, seed + 1, 3), _noise(sw, sh, scale * 0.7, seed + 2, 3)
    y, x = np.mgrid[0:sh, 0:sw].astype(np.float32)
    k = amt * max(sw, sh)
    return _sample(base, x + (qx - 0.5) * k, y + (qy - 0.5) * k)

def _flow(u, v, seed, n=7, f0=1.2, gain=0.62):
    """Organic smooth field from sine waves in random directions (no grid-aligned artefacts), about [-1,1]."""
    rng = np.random.default_rng(seed)
    out, amp, f, tot = np.zeros_like(u), 1.0, f0, 0.0
    for _ in range(n):
        a = rng.uniform(0, np.pi); ph = rng.uniform(0, 6.28)
        out += np.sin((u * np.cos(a) + v * np.sin(a)) * f * 6.28 + ph) * amp
        tot += amp; amp *= gain; f *= 1.7
    return out / tot

def _fwarp(u, v, seed, amt=0.35, n=4, f0=0.45):
    """Domain-warped flow: the field sampled at coordinates pushed around by two other fields."""
    qx, qy = _flow(u, v, seed + 1, 3, f0 * 0.7, 0.5), _flow(u, v, seed + 2, 3, f0 * 0.7, 0.5)
    rx, ry = _flow(u + qx * amt, v + qy * amt, seed + 3, 3, f0, 0.5), _flow(u + qx * amt, v + qy * amt, seed + 4, 3, f0, 0.5)
    return _flow(u + rx * amt, v + ry * amt, seed, n, f0, 0.5) * 0.5 + 0.5

def _ramp(cols, t):
    """Colour ramp: t in [0,1] across a list of colours."""
    t = np.clip(t, 0, 0.9999) * (len(cols) - 1)
    i = t.astype(np.int32); f = (t - i)[..., None]
    C = np.stack(cols)
    return C[i] * (1 - f) + C[np.minimum(i + 1, len(cols) - 1)] * f

def _stars(img, w, h, mask=None, density=0.9993, seed=77, lo=150):
    rng = np.random.default_rng(seed)
    s = rng.random((h, w)) > density
    if mask is not None:
        s &= mask
    img[s] = np.maximum(img[s], lo + rng.random((s.sum(), 1)) * (255 - lo))
    return img

def _ridge1d(w, scale, seed, octaves=6, sharp=True):
    """A 1-D fractal profile in [0,1] (mountain ridges, tree lines)."""
    n = _noise(w, 2, scale, seed, octaves)[0]
    return 1 - np.abs(n * 2 - 1) if sharp else n

def hills(p, w, h):
    """Soft rolling hills under a hazy sky, lit from a low sun (the big-hills look of modern desktops)."""
    sw, sh = max(640, w // 2), max(360, h // 2)
    u, v = _grid(sw, sh)
    asp = sw / sh
    img = _ramp([p["deep"], p["roast2"], p["coffee2"], p["latte"]], np.clip((v - 0.02) / 0.62, 0, 1) ** 1.25)
    sun = np.exp(-(((u - 0.70) * asp) ** 2 + (v - 0.42) ** 2) / 0.05)
    img = _blend(img, p["cream"], sun * 0.55)
    layers = [(0.48, p["coffee2"], 0.9, 1), (0.56, p["coffee"], 1.3, 2), (0.65, p["caramel2"], 1.0, 3),
              (0.74, p["roast2"], 1.6, 4), (0.84, p["roast"], 1.2, 5), (0.94, p["panel"], 0.9, 6)]
    for i, (base, col, fr, sd) in enumerate(layers):
        y = base + 0.07 * np.sin(u[0] * np.pi * fr + sd * 1.3) + 0.03 * np.sin(u[0] * np.pi * fr * 2.3 + sd) \
            + (_noise(sw, 1, 2, 90 + sd, 3)[0] - 0.5) * 0.04
        d = v - y[None, :]
        edge = np.clip(d * sh / 1.2, 0, 1)
        lit = np.exp(-np.clip(d, 0, None) / 0.08)                       # bright crest, darker body
        slope = np.gradient(y)[None, :] * sw                             # faces turned to the sun are lighter
        tone = col * (0.72 + 0.28 * lit[..., None]) + p["latte"] * (np.clip(-slope, 0, 1) * 0.12 * lit)[..., None]
        haze = (1 - i / len(layers)) * 0.45
        tone = tone * (1 - haze) + img * haze                           # distant hills melt into the sky
        img = _blend(img, tone, edge)
    return _finish(_soft(img, w, h, 0.6), w, h, grain=1.8, vignette=0.24)

def tide(p, w, h):
    """Big curved waves of colour stacked in depth, each casting a soft shadow on the one behind."""
    sw, sh = max(640, w // 2), max(360, h // 2)
    u, v = _grid(sw, sh)
    img = _ramp([p["deep"], p["roast2"]], v)
    cols = [p["roast2"], p["coffee2"], p["coffee"], p["caramel2"], p["caramel"], p["latte2"], p["latte"]]
    for i, col in enumerate(cols):
        a = 0.12 + i * 0.12
        y = a + 0.10 * np.sin(u[0] * np.pi * (1.0 + 0.15 * i) + i * 0.9) + 0.05 * np.sin(u[0] * np.pi * 2.6 + i * 2.1)
        d = v - y[None, :]
        img = img * (1 - 0.55 * np.exp(-np.clip(-d, 0, None) / 0.035))[..., None] * (d < 0)[..., None] + img * (d >= 0)[..., None]
        body = col * (1.12 - 0.42 * np.clip(d / 0.3, 0, 1))[..., None]          # light at the top edge
        rim = np.exp(-np.abs(d) / 0.006) * 0.5
        img = _blend(img, body, np.clip(d * sh / 1.2, 0, 1))
        img = img + rim[..., None] * p["cream"] * 0.35
    return _finish(_soft(img, w, h, 0.8), w, h, grain=2.0, vignette=0.3)

def veil(p, w, h):
    """Aurora curtains over a dark ridge, with faint stars."""
    sw, sh = max(480, w // 3), max(270, h // 3)
    u, v = _grid(sw, sh)
    img = _ramp([p["deep"] * 0.55, p["deep"], p["roast2"] * 0.8], v)
    rays = _noise(sw, 2, 40, 5, 3)[0][None, :]
    for k, (col, ph, amp) in enumerate([(p["coffee2"], 0.0, 1.0), (p["latte2"], 1.7, 0.8), (p["caramel"], 3.1, 0.55)]):
        c = 0.42 + 0.08 * k + 0.10 * np.sin(u * np.pi * 1.6 + ph) + 0.04 * np.sin(u * np.pi * 4.3 + ph * 2)
        d = v - c
        curtain = np.where(d < 0, np.exp(d / (0.22 + 0.1 * rays)), np.exp(-d / 0.018)) * (0.45 + 0.75 * rays)
        img = _blend(img, col, np.clip(curtain * amp, 0, 1) * 0.85)
    img = _soft(img, w, h, 1.2)
    U, V = _grid(w, h)
    img = _stars(img, w, h, V < 0.55, 0.9995)
    ridge = 0.86 - _ridge1d(w, 5, 61) * 0.09
    img = _blend(img, p["deep"] * 0.5, np.clip((V - ridge[None, :]) * h / 1.5, 0, 1))
    return _finish(img, w, h, grain=1.6, vignette=0.3)

def marble(p, w, h):
    """Polished marble: broad flowing bands of colour crossed by fine bright veins."""
    sw, sh = max(560, w // 3), max(315, h // 3)
    u, v = _grid(sw, sh)
    u = u * sw / sh
    f = _fwarp(u, v, 23, 0.55)
    img = _ramp([p["deep"], p["roast"], p["roast2"], p["coffee"], p["coffee2"], p["caramel"]], np.clip(f * 1.1 - 0.05, 0, 1))
    vein = np.exp(-(np.abs(np.sin(f * np.pi * 7)) / 0.05) ** 1.3)
    img = _blend(img, p["latte"], vein * 0.55)
    hair = np.exp(-(np.abs(np.sin(f * np.pi * 19 + u)) / 0.03) ** 1.2) * 0.18
    img = _blend(img, p["cream"], hair)
    sheen = np.exp(-(((u / (sw / sh) - 0.3) / 0.5) ** 2 + ((v - 0.25) / 0.45) ** 2)) * 0.10
    img = img + sheen[..., None] * 255
    return _finish(_soft(img, w, h, 0.4), w, h, grain=1.2, vignette=0.26)

def orb(p, w, h):
    """A glossy glass sphere floating in a soft-lit room."""
    sw, sh = max(640, w // 2), max(360, h // 2)
    u, v = _grid(sw, sh)
    asp = sw / sh
    img = _ramp([p["roast2"], p["deep"]], np.sqrt(((u - 0.62) * asp) ** 2 + (v - 0.45) ** 2) / 1.1)
    cx, cy, R = 0.62, 0.47, 0.29
    x, y = (u - cx) * asp / R, (v - cy) / R
    r2 = x ** 2 + y ** 2
    inside = r2 < 1
    z = np.sqrt(np.clip(1 - r2, 0, 1))
    glow = np.exp(-np.clip(np.sqrt(r2) - 1, 0, None) / 0.35)
    img = _blend(img, p["coffee2"], glow * 0.45)
    shadow = np.exp(-(((u - cx - 0.03) * asp / R) ** 2 * 0.8 + ((v - cy - 0.42) / 0.07) ** 2))
    img = img * (1 - 0.45 * shadow)[..., None]
    lx, ly, lz = -0.45, -0.55, 0.7
    lam = np.clip(x * lx + y * ly + z * lz, 0, 1)
    body = _ramp([p["roast"], p["coffee2"], p["caramel"], p["latte2"]], lam * 0.85 + (1 - z) * 0.15)
    fres = (1 - z) ** 3
    body = body + fres[..., None] * p["latte"] * 0.6
    spec = np.exp(-(((x + 0.38) / 0.18) ** 2 + ((y + 0.45) / 0.12) ** 2)) * 0.9
    body = body + spec[..., None] * 255 * 0.55
    img = _blend(img, body, np.clip((1 - np.sqrt(r2)) * R * sh / 1.0, 0, 1) * inside)
    return _finish(_soft(img, w, h, 0.4), w, h, grain=1.8, vignette=0.3)

def peaks(p, w, h):
    """Mountain ranges stepping back into mist under a big moon (far ranges pale, near ones dark)."""
    sw, sh = max(800, w // 2), max(450, h // 2)
    u, v = _grid(sw, sh)
    asp = sw / sh
    sky_lo = p["latte2"] * 0.55 + p["coffee2"] * 0.45
    img = _ramp([p["deep"] * 0.6, p["roast2"], p["coffee2"], sky_lo], np.clip(v / 0.62, 0, 1) ** 1.3)
    md = np.sqrt(((u - 0.72) * asp) ** 2 + (v - 0.22) ** 2)
    img = _blend(img, p["latte"], np.exp(-md / 0.14) * 0.32)
    img = _blend(img, p["cream"], np.clip((0.05 - md) * sh / 2, 0, 1))
    img = _stars(img, sw, sh, (v < 0.45) & (md > 0.08), 0.9988)
    n = 6
    for i in range(n):
        k = i / (n - 1)
        base = 0.48 + k * 0.42
        r = _ridge1d(sw, 2.2 + i * 0.9, 120 + i, 7)
        y = base - r * (0.16 + 0.10 * k)
        d = v - y[None, :]
        tone = sky_lo * (1 - k) ** 1.6 * 0.85 + p["deep"] * 0.55 * (1 - (1 - k) ** 1.6)
        tone = np.broadcast_to(tone, (sh, sw, 3)) * (1 + 0.10 * np.exp(-np.clip(d, 0, None) / 0.03))[..., None]
        img = _blend(img, tone, np.clip(d * sh / 1.2, 0, 1))
        mist = np.exp(-np.clip(d - 0.02, 0, None) / 0.05) * np.clip(d * 40, 0, 1) * 0.0
        fog = np.clip((v - (base - 0.02)) / 0.12, 0, 1) * np.clip(1 - (v - base) / 0.1, 0, 1) * 0.22 * (1 - k)
        img = _blend(img, sky_lo, fog + mist)
    return _finish(_soft(img, w, h, 0.4), w, h, grain=1.6, vignette=0.28)

def sea(p, w, h):
    """A moonlit sea: a quiet horizon and a glittering path of light on the water."""
    u, v = _grid(w, h)
    asp = w / h
    hz = 0.62
    img = _ramp([p["deep"] * 0.6, p["roast2"], p["coffee2"], p["latte2"] * 0.8], np.clip(v / hz, 0, 1) ** 1.7)
    mx, my = 0.5, 0.34
    md = np.sqrt(((u - mx) * asp) ** 2 + (v - my) ** 2)
    img = _blend(img, p["latte"], np.exp(-md / 0.15) * 0.35)
    img = _blend(img, p["cream"], np.clip((0.042 - md) * h / 2, 0, 1))
    img = _stars(img, w, h, (v < hz - 0.08) & (md > 0.06), 0.99965)
    depth = np.clip((v - hz) / (1 - hz), 0, 1)
    sea_c = _ramp([p["roast2"] * 0.9, p["deep"] * 0.7], depth ** 0.7)
    rng = np.random.default_rng(31)
    ripples = np.asarray(Image.fromarray(rng.random((max(60, h // 5), max(24, w // 60))).astype(np.float32))
                         .resize((w, h), Image.BICUBIC), np.float32)
    path = np.exp(-((u - mx) * asp / (0.012 + 0.16 * depth)) ** 2)
    glitter = np.clip((ripples - 0.6) * 6, 0, 1) * path
    sea_c = sea_c + glitter[..., None] * p["cream"] * 0.8 + (path * 0.10)[..., None] * p["latte"]
    sea_c = sea_c + (np.clip((ripples - 0.75) * 4, 0, 1) * 0.06 * (1 - depth))[..., None] * p["latte"]
    img = np.where((v >= hz)[..., None], sea_c, img)
    img = img + (np.exp(-np.abs(v - hz) * h / 2) * 0.12)[..., None] * p["latte"]
    return _finish(img, w, h, grain=1.6, vignette=0.25)

def arcs(p, w, h):
    """Bauhaus tiles: quarter circles and half moons in flat theme colours."""
    rng = np.random.default_rng(44)
    sw, sh = w, h
    rows = 4; cols = max(4, round(rows * w / h))
    tile = w / cols
    rows = int(np.ceil(h / tile))
    u, v = np.mgrid[0:sh, 0:sw].astype(np.float32)[::-1]
    pal = [p["panel"], p["roast"], p["coffee"], p["caramel"], p["latte"], p["coffee2"], p["roast2"], p["caramel2"]]
    img = np.zeros((sh, sw, 3), np.float32)
    tx, ty = (u // tile).astype(np.int32), (v // tile).astype(np.int32)
    lx, ly = (u % tile) / tile, (v % tile) / tile
    picks = rng.integers(0, len(pal), (rows + 1, cols + 1, 2))
    kinds = rng.integers(0, 4, (rows + 1, cols + 1))
    corner = rng.integers(0, 4, (rows + 1, cols + 1))
    bg = np.stack(pal)[picks[ty, tx, 0]]
    fg = np.stack(pal)[picks[ty, tx, 1]]
    k, c = kinds[ty, tx], corner[ty, tx]
    cx, cy = np.where((c == 1) | (c == 2), 1.0, 0.0), np.where(c >= 2, 1.0, 0.0)
    d_corner = np.sqrt((lx - cx) ** 2 + (ly - cy) ** 2)
    d_mid = np.sqrt((lx - 0.5) ** 2 + (ly - np.where(c % 2 == 0, 0.0, 1.0)) ** 2)
    aa = 1.5 / tile
    m = np.select([k == 0, k == 1, k == 2, k == 3],
                  [np.clip((1 - d_corner) / aa, 0, 1),
                   np.clip((0.5 - d_mid) / aa, 0, 1),
                   np.clip((0.36 - np.sqrt((lx - .5) ** 2 + (ly - .5) ** 2)) / aa, 0, 1),
                   np.clip((1 - d_corner) / aa, 0, 1) * np.clip((d_corner - 0.5) / aa, 0, 1)])
    img = bg * (1 - m[..., None]) + fg * m[..., None]
    U, V = _grid(w, h)
    img = img * (0.78 + 0.22 * np.exp(-(((U - 0.3) / 0.6) ** 2 + ((V - 0.2) / 0.7) ** 2)))[..., None]
    return _finish(img, w, h, grain=3.0, vignette=0.2)

def smoke(p, w, h):
    """Silky wisps of smoke curling through the dark."""
    sw, sh = max(640, w // 2), max(360, h // 2)
    u, v = _grid(sw, sh)
    f = _fwarp(u * sw / sh, v, 51, 0.7, 3, 0.4)
    img = _ramp([p["deep"] * 0.7, p["deep"], p["roast"]], v * 0.5 + f * 0.5)
    light = np.exp(-(((u - 0.55) / 0.5) ** 2 + ((v - 0.5) / 0.5) ** 2))
    for lvl, col, a in [(0.36, p["coffee2"], 0.5), (0.46, p["latte"], 0.75), (0.56, p["caramel2"], 0.5), (0.66, p["cream"], 0.4)]:
        wisp = np.exp(-((f - lvl) / 0.010) ** 2) + 0.4 * np.exp(-((f - lvl) / 0.045) ** 2)
        img = _blend(img, col, np.clip(wisp * light * a, 0, 1))
    return _finish(_soft(img, w, h, 0.6), w, h, grain=2.0, vignette=0.32)

def dots(p, w, h):
    """Swiss halftone: a field of dots that swell towards the light."""
    sw, sh = w, h
    U, V = _grid(sw, sh)
    asp = w / h
    cell = max(10, w // 90)
    y, x = np.mgrid[0:sh, 0:sw].astype(np.float32)
    cx, cy = (np.floor(x / cell) + 0.5) * cell, (np.floor(y / cell) + 0.5) * cell
    fu, fv = cx / sw, cy / sh
    field = np.exp(-(((fu - 0.72) * asp) ** 2 + (fv - 0.6) ** 2) / 0.28)
    field = field * (0.85 + 0.3 * _sample(_noise(sw // 8, sh // 8, 2, 8, 3), cx / 8, cy / 8))
    r = cell * 0.5 * np.clip(field, 0.06, 1) ** 0.8
    d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    m = np.clip(r - d + 0.5, 0, 1)
    bg = _ramp([p["deep"], p["panel"]], V)
    col = _ramp([p["roast2"], p["coffee2"], p["caramel"], p["latte"]], np.clip(field, 0, 1))
    img = bg * (1 - m[..., None]) + col * m[..., None]
    return _finish(img, w, h, grain=1.2, vignette=0.2)

def galaxy(p, w, h):
    """A spiral galaxy turning slowly in deep space."""
    sw, sh = max(640, w // 2), max(360, h // 2)
    u, v = _grid(sw, sh)
    asp = sw / sh
    x, y = (u - 0.58) * asp, (v - 0.5)
    # tilt the disc
    xr, yr = x * 0.92 + y * 0.38, (-x * 0.38 + y * 0.92) * 2.1
    r = np.sqrt(xr ** 2 + yr ** 2) + 1e-4
    th = np.arctan2(yr, xr)
    n = _noise(sw, sh, 6, 71, 4)
    arms = (np.cos(2 * (th - 3.2 * np.log(r)) + (n - 0.5) * 1.2) * 0.5 + 0.5) ** 1.6
    disc = np.exp(-r / 0.30)
    dust = (arms * 0.85 + 0.15) * disc * (0.7 + 0.9 * n) * 1.25
    img = np.zeros((sh, sw, 3), np.float32) + p["deep"] * 0.45
    img = _blend(img, p["roast2"], np.clip(np.exp(-r / 0.5) * 0.6, 0, 1))
    img = _blend(img, p["coffee2"], np.clip(dust * 1.6, 0, 1))
    img = _blend(img, p["latte2"], np.clip(dust * 2.0 - 0.5, 0, 1))
    img = _blend(img, p["cream"], np.exp(-r / 0.035) * 0.95)
    img = _blend(img, p["caramel"], np.exp(-r / 0.09) * 0.4)
    img = _soft(img, w, h, 0.6)
    img = _stars(img, w, h, None, 0.9992, 7)
    return _finish(img, w, h, grain=1.2, vignette=0.34)

def pines(p, w, h):
    """Rows of pine trees fading into the morning fog (far rows pale, near rows dark)."""
    sw, sh = max(960, w // 2), max(540, h // 2)
    u, v = _grid(sw, sh)
    asp = sw / sh
    sky_lo = p["latte2"] * 0.6 + p["coffee2"] * 0.4
    img = _ramp([p["roast2"], p["coffee2"], sky_lo, p["latte"]], np.clip(v / 0.72, 0, 1))
    img = _blend(img, p["cream"], np.exp(-(((u - 0.5) * asp) ** 2 + (v - 0.48) ** 2) / 0.03) * 0.35)
    rng = np.random.default_rng(19)
    X = np.arange(sw, dtype=np.float32)
    n = 5
    for i in range(n):
        k = i / (n - 1)
        base = 0.55 + k * 0.40
        th = 0.07 + 0.16 * k
        top = np.full(sw, 2.0, np.float32)
        hill = base + 0.02 * np.sin(u[0] * np.pi * (1.3 + i * 0.4) + i)
        count = int((60 - 40 * k) * sw / 960)
        for _ in range(count):
            x0 = rng.uniform(-20, sw + 20); ht = th * rng.uniform(0.55, 1.2); wd = ht * sh * rng.uniform(0.15, 0.2)
            dx = np.abs(X - x0) / wd
            tier = 0.9 + 0.1 * (((ht * sh - (hill[0] * sh - 0)) * 0 + (X - x0) * 0 + 1))
            prof = hill - ht * np.clip(1 - dx, 0, 1) ** 1.05 * tier
            top = np.minimum(top, np.where(dx < 1, prof, 2.0))
        top = np.minimum(top, hill)
        d = v - top[None, :]
        tone = sky_lo * (1 - k) ** 1.4 * 0.78 + p["deep"] * 0.5 * (1 - (1 - k) ** 1.4)
        img = _blend(img, np.broadcast_to(tone, (sh, sw, 3)), np.clip(d * sh / 1.0, 0, 1))
        fog = np.clip((v - (base - 0.05)) / 0.08, 0, 1) * np.clip(1 - (v - base) / 0.06, 0, 1) * 0.3 * (1 - k)
        img = _blend(img, sky_lo, fog)
    return _finish(_soft(img, w, h, 0.3), w, h, grain=1.8, vignette=0.26)

def skyline(p, w, h):
    """A city at dusk: towers against a glowing sky, windows lighting up."""
    sw, sh = max(960, w // 2), max(540, h // 2)
    u, v = _grid(sw, sh)
    img = _ramp([p["deep"] * 0.7, p["roast2"], p["coffee2"], p["caramel"], p["latte"]], np.clip(v / 0.78, 0, 1) ** 1.3)
    rng = np.random.default_rng(88)
    for layer, (base, col, hmax, lit) in enumerate([(0.78, p["coffee"] * 0.8, 0.30, 0.0), (0.86, p["roast"], 0.42, 0.35), (1.0, p["panel"] * 0.8, 0.5, 0.5)]):
        x = 0
        tops = np.full(sw, 2.0, np.float32); wins = np.zeros((sh, sw), np.float32)
        while x < sw:
            bw = int(rng.uniform(0.025, 0.07) * sw); top = base - rng.uniform(0.08, hmax) * (0.6 + 0.4 * rng.random())
            tops[x:x + bw] = min(top, base)
            if lit:
                gx, gy = max(3, bw // 7), max(4, sh // 90)
                for wy in range(int(top * sh) + gy, sh, gy * 2):
                    for wx in range(x + gx, x + bw - gx, gx * 2):
                        if rng.random() < lit * 0.55:
                            wins[wy:wy + gy, wx:wx + gx] = rng.uniform(0.4, 1)
            x += bw + int(rng.uniform(0, 0.01) * sw)
        m = np.clip((v - tops[None, :]) * sh, 0, 1)
        img = _blend(img, col, m)
        img = _blend(img, p["latte"], wins * m * 0.85)
    img = _blend(img, p["caramel"], np.exp(-((v - 0.74) / 0.05) ** 2) * 0.18)
    return _finish(_soft(img, w, h, 0.2), w, h, grain=2.0, vignette=0.26)

def sound(p, w, h):
    """A soundwave of fine bars, mirrored like a reflection on glass."""
    sw, sh = w, h
    U, V = _grid(sw, sh)
    img = _ramp([p["deep"], p["panel"], p["deep"]], V)
    bars = 140
    bw = sw / bars
    idx = np.floor(U * bars)
    t = (idx + 0.5) / bars
    env = np.exp(-((t - 0.5) / 0.26) ** 2)
    amp = env * (0.35 + 0.65 * _noise(bars, 2, 9, 3, 3)[0][idx.astype(np.int32)])
    amp = amp * (0.75 + 0.25 * np.sin(t * 40))
    hgt = amp * 0.32
    cy = 0.55
    inbar = np.abs((U * bars) - idx - 0.5) < 0.32
    up = (V < cy) & (V > cy - hgt) & inbar
    dn = (V >= cy) & (V < cy + hgt * 0.55) & inbar
    col = _ramp([p["coffee2"], p["caramel"], p["latte"], p["cream"]], np.clip((cy - V) / 0.32, 0, 1) * 0.6 + env * 0.4)
    img = np.where(up[..., None], col, img)
    refl = np.clip(1 - (V - cy) / 0.18, 0, 1) * 0.35
    img = np.where(dn[..., None], img * (1 - refl[..., None]) + col * refl[..., None], img)
    glow = np.exp(-(((U - 0.5) / 0.3) ** 2 + ((V - cy) / 0.2) ** 2)) * 0.18
    img = _blend(img, p["coffee2"], glow)
    img = _soft(img, w, h, 0.6) if w < 1200 else np.asarray(Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6)), np.float32)
    return _finish(img, w, h, grain=1.4, vignette=0.3)

def luna(p, w, h):
    """A great moon low over the horizon, craters in soft relief."""
    sw, sh = max(800, w // 2), max(450, h // 2)
    u, v = _grid(sw, sh)
    asp = sw / sh
    img = _ramp([p["deep"] * 0.6, p["roast2"] * 0.9, p["coffee2"]], np.clip(v / 0.95, 0, 1) ** 1.8)
    cx, cy, R = 0.66, 0.46, 0.27
    x, y = (u - cx) * asp / R, (v - cy) / R
    r2 = x ** 2 + y ** 2
    z = np.sqrt(np.clip(1 - r2, 0, 1))
    img = _blend(img, p["latte2"], np.exp(-np.clip(np.sqrt(r2) - 1, 0, None) / 0.25) * 0.35)
    img = _stars(img, sw, sh, r2 > 1.6, 0.9988)
    cr = _noise(sw, sh, 5, 13, 5)
    cr2 = _noise(sw, sh, 14, 17, 3)
    lam = np.clip(x * -0.55 + y * -0.25 + z * 0.8, 0, 1)
    surf = _ramp([p["roast"], p["coffee"], p["latte"], p["cream"]], np.clip(lam * 0.85 + (cr - 0.5) * 0.35 + (cr2 - 0.5) * 0.12, 0, 1))
    img = _blend(img, surf, np.clip((1 - np.sqrt(r2)) * R * sh / 1.0, 0, 1))
    hz = 0.86 - _ridge1d(sw, 3, 5, 5, False) * 0.05
    img = _blend(img, p["deep"] * 0.5, np.clip((v - hz[None, :]) * sh, 0, 1))
    return _finish(_soft(img, w, h, 0.3), w, h, grain=1.4, vignette=0.3)

STYLES.update({
    "hills":   ("Hills",    "Soft rolling hills under a hazy sky"),
    "tide":    ("Tide",     "Big curved waves of colour, stacked in depth"),
    "veil":    ("Aurora",   "Northern-light curtains over a dark ridge"),
    "marble":  ("Marble",   "Polished stone with bright, fine veins"),
    "orb":     ("Orb",      "A glossy glass sphere in a soft-lit room"),
    "peaks":   ("Peaks",    "Mountain ranges in mist under a big moon"),
    "sea":     ("Moonlit",  "A glittering path of light on a quiet sea"),
    "arcs":    ("Bauhaus",  "Flat tiles of quarter circles and half moons"),
    "smoke":   ("Smoke",    "Silky wisps curling through the dark"),
    "dots":    ("Halftone", "A field of dots that swell towards the light"),
    "galaxy":  ("Galaxy",   "A spiral galaxy turning in deep space"),
    "pines":   ("Pines",    "Rows of pine trees fading into fog"),
    "skyline": ("Skyline",  "Towers at dusk, windows lighting up"),
    "sound":   ("Soundwave","A mirrored wave of fine bars"),
    "luna":    ("Luna",     "A great moon low over the horizon"),
})

FUNCS = {"mesh": mesh, "silk": silk, "dunes": dunes, "glass": glass, "horizon": horizon, "topo": topo,
         "nebula": nebula, "ribbons": ribbons, "orbit": orbit, "grain": grain_style,
         "bloom": bloom, "prism": prism, "rain": rain, "flow": flow,
         "hills": hills, "tide": tide, "veil": veil, "marble": marble, "orb": orb, "peaks": peaks, "sea": sea,
         "arcs": arcs, "smoke": smoke, "dots": dots, "galaxy": galaxy, "pines": pines, "skyline": skyline,
         "sound": sound, "luna": luna}

# ----------------------------------------------------------------- collection 3 (v2.3)
def lava(p, w, h):
    """Soft glowing blobs drifting together, like a lava lamp seen up close."""
    sw, sh = max(480, w // 3), max(270, h // 3)
    u, v = _grid(sw, sh)
    asp = sw / sh
    rng = np.random.default_rng(64)
    field = np.zeros((sh, sw), np.float32)
    for _ in range(8):
        cx, cy, r = rng.uniform(0.1, 0.9), rng.uniform(0.1, 0.9), rng.uniform(0.11, 0.22)
        field += r ** 2 / (((u - cx) * asp) ** 2 + (v - cy) ** 2 + 1e-4)
    img = _ramp([p["deep"], p["roast"]], v)
    inside = np.clip((field - 1.0) * 2.2, 0, 1)
    body = _ramp([p["roast2"], p["coffee2"], p["caramel"], p["latte2"]], np.clip((field - 1) / 6, 0, 1))
    rim = np.exp(-((field - 1.05) / 0.12) ** 2) * 0.35
    img = _blend(img, p["coffee2"], np.clip(field / 1.2, 0, 1) ** 2 * 0.35)
    img = _blend(img, body, inside)
    img = _blend(img, p["latte"], rim)
    return _finish(_soft(img, w, h, 1.0), w, h, grain=2.0, vignette=0.3)

def synth(p, w, h):
    """A retro horizon: a striped sun over a glowing perspective grid."""
    u, v = _grid(w, h)
    asp = w / h
    hz = 0.6
    img = _ramp([p["deep"] * 0.6, p["roast2"], p["coffee2"], p["caramel2"]], np.clip(v / hz, 0, 1) ** 1.5)
    img = _stars(img, w, h, v < hz - 0.2, 0.9994)
    sd = np.sqrt(((u - 0.5) * asp) ** 2 + (v - hz + 0.02) ** 2)
    R = 0.24
    sun = _ramp([p["cream"], p["latte"], p["caramel"], p["coffee2"]], np.clip((v - (hz - 0.02 - R)) / (R * 1.1), 0, 1))
    stripes = np.where(v > hz - 0.13, (np.sin((v - hz) * h / (h * 0.0085)) > -0.2 + (v - (hz - 0.13)) * 9), True)
    img = _blend(img, p["latte"], np.exp(-np.clip(sd - R, 0, None) / 0.08) * 0.4)
    img = _blend(img, sun, np.clip((R - sd) * h / 1.5, 0, 1) * stripes * (v < hz))
    g = v > hz
    z = 1 / np.maximum(v - hz, 1e-3)
    gx = (u - 0.5) * z * 0.9
    gz = z * 0.12
    lines = np.maximum(np.clip(1 - np.abs(gx - np.round(gx)) / (0.03 * z * 0.12 + 0.02), 0, 1),
                       np.clip(1 - np.abs(gz - np.round(gz)) / (0.06 * z * 0.04 + 0.02), 0, 1))
    floor = _ramp([p["roast2"] * 0.6, p["deep"] * 0.7], np.clip((v - hz) / (1 - hz), 0, 1))
    floor = floor + (lines * np.clip((v - hz) * 6, 0, 1) ** 0.5)[..., None] * p["latte2"] * 0.9
    img = np.where(g[..., None], floor, img)
    img = img + (np.exp(-np.abs(v - hz) * h / 6) * 0.5)[..., None] * p["latte"]
    return _finish(img, w, h, grain=1.6, vignette=0.28)

def clouds(p, w, h):
    """Soft evening clouds catching the last light."""
    sw, sh = max(640, w // 2), max(360, h // 2)
    u, v = _grid(sw, sh)
    img = _ramp([p["roast2"], p["coffee2"], p["caramel"], p["latte"]], np.clip(v / 0.95, 0, 1) ** 1.2)
    sun = np.exp(-(((u - 0.3) * sw / sh) ** 2 + (v - 0.82) ** 2) / 0.06)
    img = _blend(img, p["cream"], sun * 0.6)
    for k, (y0, sc, sd, a) in enumerate([(0.25, 1.4, 3, 0.85), (0.45, 2.0, 5, 0.8), (0.65, 2.8, 7, 0.75)]):
        n = _fwarp(u * 1.6 * sw / sh * sc / 2, v * sc, 300 + sd, 0.3, 4, 0.6)
        band = np.exp(-((v - y0) / (0.13 + 0.03 * k)) ** 2)
        dens = np.clip((n * band - 0.32) * 4, 0, 1)
        lit = np.clip(1 - (v - (y0 - 0.06)) / 0.18, 0, 1)      # tops catch the light
        col = p["roast"] * (1 - lit[..., None]) + (p["latte"] * 0.6 + p["cream"] * 0.4) * lit[..., None]
        col = col * (1 - sun[..., None] * 0.2) + p["cream"] * sun[..., None] * 0.2
        img = _blend(img, col, dens * a)
    return _finish(_soft(img, w, h, 0.6), w, h, grain=1.8, vignette=0.24)

def mosaic(p, w, h):
    """Stained-glass cells, each lit a little differently, with dark leading between them."""
    sw, sh = max(480, w // 3), max(270, h // 3)
    rng = np.random.default_rng(52)
    n = 110
    pts = np.stack([rng.uniform(0, sw, n), rng.uniform(0, sh, n)], 1).astype(np.float32)
    y, x = np.mgrid[0:sh, 0:sw].astype(np.float32)
    d = (x[..., None] - pts[:, 0]) ** 2 + (y[..., None] - pts[:, 1]) ** 2
    order = np.argsort(d, axis=2)
    i1 = order[..., 0]
    d1 = np.take_along_axis(d, order[..., :1], 2)[..., 0]
    d2 = np.take_along_axis(d, order[..., 1:2], 2)[..., 0]
    edge = np.clip((np.sqrt(d2) - np.sqrt(d1)) / 2.2, 0, 1)
    U, V = pts[:, 0] / sw, pts[:, 1] / sh
    light = np.exp(-(((U - 0.7) / 0.5) ** 2 + ((V - 0.3) / 0.6) ** 2)) * 0.8 + rng.uniform(0, 0.25, n)
    cols = _ramp([p["roast"], p["coffee"], p["coffee2"], p["caramel"], p["latte"], p["latte2"]], np.clip(light, 0, 1))
    img = cols[i1] * (0.82 + 0.18 * (1 - np.sqrt(d1) / 60).clip(0, 1))[..., None]
    img = _blend(np.zeros_like(img) + p["deep"] * 0.6, img, edge)
    return _finish(_soft(img, w, h, 0.5), w, h, grain=2.4, vignette=0.3)

def seventies(p, w, h):
    """Retro rounded stripes sweeping across, in warm stacked bands."""
    u, v = _grid(w, h)
    asp = w / h
    x, y = (u - 0.08) * asp, v - 1.15
    r = np.sqrt(x ** 2 + y ** 2)
    cols = [p["deep"], p["roast"], p["coffee"], p["caramel"], p["latte"], p["cream"], p["latte2"], p["caramel2"], p["coffee2"], p["roast2"]]
    band = 0.075
    k = np.floor(r / band).astype(np.int32)
    img = np.stack(cols)[np.clip(k - 6, 0, len(cols) - 1) % len(cols)]
    img = np.where((k < 6)[..., None], np.zeros_like(img) + p["deep"], img)
    img = np.where((k > 6 + len(cols) - 1)[..., None], np.zeros_like(img) + p["panel"], img)
    edge = np.abs(r / band - np.round(r / band))
    img = img * (1 - 0.25 * np.clip(1 - edge * h * band / 1.5, 0, 1))[..., None]
    return _finish(img, w, h, grain=3.2, vignette=0.22)

def ripple(p, w, h):
    """Rings spreading across still water from a few falling drops."""
    sw, sh = max(640, w // 2), max(360, h // 2)
    u, v = _grid(sw, sh)
    asp = sw / sh
    hgt = np.zeros((sh, sw), np.float32)
    for cx, cy, ph, a in [(0.62, 0.52, 0.0, 1.0), (0.3, 0.3, 1.7, 0.6), (0.82, 0.22, 3.1, 0.45)]:
        r = np.sqrt(((u - cx) * asp) ** 2 + (v - cy) ** 2)
        hgt += np.sin(r * 34 - ph) * np.exp(-r / 0.22) * np.clip(r * 30, 0, 1) * a
    gy, gx = np.gradient(hgt)
    k = (gx * -0.6 + gy * -0.8) * sh * 0.07
    img = _ramp([p["deep"], p["roast2"], p["coffee2"]], np.clip(v * 0.6 + 0.25 * (1 - u), 0, 1))
    img = _blend(img, p["latte"], np.clip(k, 0, 1) ** 1.5 * 0.55)
    img = img * (1 - np.clip(-k, 0, 1) * 0.35)[..., None]
    return _finish(_soft(img, w, h, 0.6), w, h, grain=1.6, vignette=0.3)

def neon(p, w, h):
    """Glowing neon tubes bending through the dark."""
    sw, sh = max(640, w // 2), max(360, h // 2)
    u, v = _grid(sw, sh)
    img = np.zeros((sh, sw, 3), np.float32) + p["deep"] * 0.55
    for i, (col, ph, y0, amp) in enumerate([(p["latte2"], 0.0, 0.38, 0.14), (p["caramel"], 1.9, 0.55, 0.11), (p["coffee2"], 3.4, 0.68, 0.16)]):
        c = y0 + amp * np.sin(u * np.pi * (1.4 + i * 0.3) + ph) + 0.03 * np.sin(u * np.pi * 5 + ph)
        d = np.abs(v - c)
        core = np.exp(-(d / 0.0035) ** 2)
        glow = np.exp(-d / 0.03) * 0.5 + np.exp(-d / 0.12) * 0.25
        img = img + glow[..., None] * col * 0.9 + core[..., None] * (col * 0.4 + 255 * 0.6)
    floor = np.exp(-((v - 0.9) / 0.12) ** 2) * 0.12
    img = img + floor[..., None] * p["coffee2"]
    return _finish(_soft(img, w, h, 0.4), w, h, grain=1.6, vignette=0.32)

STYLES.update({
    "lava":      ("Lava",      "Soft glowing blobs drifting together"),
    "synth":     ("Retro",     "A striped sun over a glowing grid"),
    "clouds":    ("Clouds",    "Evening clouds catching the last light"),
    "mosaic":    ("Mosaic",    "Stained-glass cells with dark leading"),
    "seventies": ("Seventies", "Rounded retro stripes in warm bands"),
    "ripple":    ("Ripple",    "Rings spreading across still water"),
    "neon":      ("Neon",      "Glowing tubes bending through the dark"),
})
FUNCS.update({"lava": lava, "synth": synth, "clouds": clouds, "mosaic": mosaic, "seventies": seventies,
              "ripple": ripple, "neon": neon})

CATEGORY = {**{k: "scene" for k in ("hills", "peaks", "pines", "dunes", "horizon", "sea", "skyline", "luna", "orbit", "veil",
                                    "clouds", "synth", "ripple")},
            **{k: "abstract" for k in ("tide", "marble", "smoke", "orb", "silk", "ribbons", "mesh", "glass", "bloom", "nebula",
                                       "galaxy", "lava", "neon")},
            **{k: "graphic" for k in ("arcs", "dots", "prism", "topo", "flow", "sound", "rain", "grain", "mosaic", "seventies")}}

# soft, blurred styles that read as low-res on a big screen: kept working for anyone who picked one, but no longer
# offered in the gallery or used by rotation
HIDDEN = {"mesh", "silk", "glass", "nebula", "grain", "bloom", "rain", "flow", "smoke", "dots", "lava", "clouds",
          "ripple", "ribbons", "orb", "marble"}

def render(theme, style, w, h):
    return FUNCS[style](palette(theme), int(w), int(h))

def path_for(key, style, w, h):
    return os.path.join(os.path.expanduser("~"), "Pictures", "Wallpapers", "Espresso", f"{key}-{style}-{w}x{h}-v24.jpg")   # bump with palette changes

def save_for(key, theme, style, w, h):
    out = path_for(key, style, w, h)
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        render(theme, style, w, h).save(out, quality=95, subsampling=0)
    return out
