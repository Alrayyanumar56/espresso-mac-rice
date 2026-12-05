"""Extra Espresso wallpaper styles. Usage: python wall_styles.py <out.jpg> <aurora|minimal>
Colours are coffee hex values on purpose: theme.py re-tints them per theme."""
import sys
import numpy as np
from PIL import Image, ImageFilter

W, H = 2560, 1440

def hexc(s):
    return np.array([int(s[i:i + 2], 16) for i in (1, 3, 5)], np.float32)

def grain(arr, amount=2.0, seed=7):
    rng = np.random.default_rng(seed)
    return arr + rng.normal(0, amount, arr.shape[:2])[..., None]

def aurora():
    s = 4  # draw small, blur, upscale: smooth and fast
    w, h = W // s, H // s
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = x / w, y / h
    img = np.zeros((h, w, 3), np.float32) + hexc("#120C09")
    blobs = [  # cx, cy, rx, ry, colour, strength
        (0.18, 0.78, 0.55, 0.38, "#6F4E37", 0.95),
        (0.72, 0.70, 0.50, 0.42, "#A47B55", 0.85),
        (0.50, 0.95, 0.70, 0.30, "#C8A27A", 0.80),
        (0.86, 0.28, 0.34, 0.30, "#8B5E3C", 0.55),
        (0.30, 0.30, 0.30, 0.24, "#4E3424", 0.60),
        (0.60, 0.86, 0.26, 0.16, "#E6CBA8", 0.55),
    ]
    for cx, cy, rx, ry, col, k in blobs:
        d = ((u - cx) / rx) ** 2 + ((v - cy) / ry) ** 2
        m = np.exp(-d * 2.2)[..., None] * k
        img = img * (1 - m) + hexc(col) * m
    vig = 1 - 0.35 * (((u - 0.5) * 1.1) ** 2 + ((v - 0.45) * 1.3) ** 2)
    img *= vig[..., None]
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(18))
    im = im.resize((W, H), Image.BICUBIC)
    return np.asarray(im).astype(np.float32)

def minimal():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = x / W, y / H
    t = np.clip(u * 0.55 + v * 0.45, 0, 1)[..., None]
    img = hexc("#1A120E") * (1 - t) + hexc("#2A1C15") * t
    g = np.exp(-(((u - 0.78) / 0.32) ** 2 + ((v - 0.82) / 0.28) ** 2))[..., None]
    img = img * (1 - g * 0.55) + hexc("#7A5238") * g * 0.55
    g2 = np.exp(-(((u - 0.22) / 0.25) ** 2 + ((v - 0.15) / 0.22) ** 2))[..., None]
    img = img * (1 - g2 * 0.25) + hexc("#4E3424") * g2 * 0.25
    return img

if __name__ == "__main__":
    out, style = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "aurora")
    arr = {"aurora": aurora, "minimal": minimal}[style]()
    Image.fromarray(np.clip(grain(arr), 0, 255).astype(np.uint8)).save(out, quality=95)
    print("saved", out)
