import numpy as np
from PIL import Image, ImageFilter
import sys

W, H = 2560, 1440
S = 2  # supersample
w, h = W * S, H * S
y, x = np.mgrid[0:h, 0:w].astype(np.float32)
u, v = x / w, y / h

def hexc(s):
    return np.array([int(s[i:i+2], 16) for i in (1, 3, 5)], np.float32)

# Background: deep espresso radial glow
bg_dark, bg_mid = hexc("#120C09"), hexc("#2A1C15")
d = np.sqrt((u - 0.72) ** 2 * 1.6 + (v - 0.18) ** 2)
t = np.clip(1 - d / 1.1, 0, 1) ** 1.6
img = bg_dark[None, None] * (1 - t[..., None]) + bg_mid[None, None] * t[..., None]

# Layered flowing waves (back to front), macOS-style
layers = [
    # base y, amplitude, freq, phase, top color, bottom color, alpha
    (0.42, 0.07, 1.3, 0.4, "#5A3D2B", "#2B1C14", 0.85),
    (0.52, 0.08, 1.1, 1.9, "#8B5E3C", "#3A261A", 0.90),
    (0.62, 0.06, 1.6, 3.1, "#C8A27A", "#6F4E37", 0.92),
    (0.71, 0.07, 0.9, 4.6, "#E6CBA8", "#9A6B47", 0.88),
    (0.80, 0.05, 1.4, 0.9, "#7A5238", "#24170F", 0.95),
    (0.90, 0.04, 1.2, 2.5, "#3B271B", "#120C09", 1.0),
]
for base, amp, f, ph, ctop, cbot, a in layers:
    edge = base + amp * np.sin(2 * np.pi * (f * u) + ph) + amp * 0.35 * np.sin(2 * np.pi * (2.3 * f * u) + ph * 1.7)
    dist = (v - edge) * h  # px below edge
    mask = np.clip(dist / (3 * S) + 0.5, 0, 1)  # antialiased edge
    depth = np.clip((v - edge) / 0.35, 0, 1)
    col = hexc(ctop)[None, None] * (1 - depth[..., None]) + hexc(cbot)[None, None] * depth[..., None]
    # sheen along the crest
    sheen = np.exp(-np.clip(dist, 0, None) / (40 * S)) * 0.18
    col = col + (255 - col) * sheen[..., None]
    # soft shadow above crest onto previous layer
    shadow = np.exp(-np.clip(-dist, 0, None) / (60 * S)) * (dist < 0) * 0.35
    img = img * (1 - shadow[..., None])
    m = (mask * a)[..., None]
    img = img * (1 - m) + col * m

im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((W, H), Image.LANCZOS)
im = im.filter(ImageFilter.GaussianBlur(0.6))
arr = np.asarray(im).astype(np.float32)
rng = np.random.default_rng(7)
arr += rng.normal(0, 2.2, arr.shape[:2])[..., None]  # film grain
Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(sys.argv[1], quality=95)
print("saved", sys.argv[1])
