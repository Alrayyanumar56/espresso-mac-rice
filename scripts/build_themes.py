"""Writes themes/themes.json: 22 hand-tuned themes, plus 10 taken from the artwork gallery's best palettes.

    python build_themes.py ../themes/themes.json"""
import json, os, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artfx

T = [  # key, title, emoji, hue, sat, vivid, ahue, hue2 (wallpaper), wall, blurb
    ("espresso", "Espresso", "☕", None, 1.0, 0, None, None, "dunes", "the original: coffee browns, latte accent"),
    ("magma", "Magma", "🌋", 6, 1.15, 0.86, 30, 0, "peaks", "black-red glass, molten orange accents"),
    ("saffron", "Saffron", "🌻", 40, 1.1, 0.84, None, 18, "arcs", "rich gold, bold and warm"),
    ("matcha", "Matcha", "🍵", 92, 0.85, 0.66, None, 60, "topo", "fresh tea green"),
    ("emerald", "Emerald", "💚", 142, 1.0, 0.76, None, 170, "pines", "deep jewel green"),
    ("lagoon", "Lagoon", "🏝️", 170, 1.0, 0.78, None, 150, "sea", "turquoise water"),
    ("ocean", "Ocean", "🌊", 192, 1.0, 0.8, None, 215, "tide", "clear cyan over deep sea blue"),
    ("cobalt", "Cobalt", "💎", 218, 1.05, 0.86, None, 196, "prism", "pure saturated blue"),
    ("indigo", "Indigo", "🔭", 244, 1.0, 0.8, None, 268, "galaxy", "deep-space indigo"),
    ("lavender", "Lavender", "💜", 270, 0.85, 0.62, None, 300, "hills", "soft lilac, calm and light"),
    ("orchid", "Orchid", "🪻", 298, 1.0, 0.8, None, 268, "luna", "vivid magenta-violet"),
    ("sakura", "Sakura", "🌸", 334, 0.85, 0.7, None, 18, "seventies", "blossom pink"),
    ("crimson", "Crimson", "🍒", 352, 1.1, 0.86, None, 330, "skyline", "a true, glossy red"),
    ("midnight", "Midnight", "🌙", 224, 0.9, 0.82, 42, 42, "orbit", "navy glass with gold accents"),
    ("koi", "Koi", "🎏", 182, 0.9, 0.84, 22, 20, "mosaic", "dark teal water, bright orange fish"),
    ("dusk", "Dusk", "🌆", 266, 0.9, 0.8, 6, 18, "horizon", "violet sky, a coral sun"),
    ("aurora", "Aurora", "🌌", 208, 0.9, 0.8, 145, 145, "veil", "night-blue glass, aurora-green light"),
    ("sonoma", "Sonoma", "🌄", 346, 0.9, 0.82, 28, 28, "hills", "rose-tinted glass, apricot sunset accents"),
    ("synthwave", "Synthwave", "🌇", 278, 1.0, 0.88, 322, 190, "synth", "80s purple and hot pink"),
    ("electric", "Electric", "⚡", 232, 0.95, 0.9, 186, 186, "neon", "dark blue glass, neon-cyan accents"),
    ("nordic", "Nordic", "🏔️", 210, 0.4, 0.34, None, 190, "peaks", "quiet slate and glacier blue"),
    ("graphite", "Graphite", "🩶", 215, 0.08, 0.0, None, None, "sound", "neutral greys, minimal"),
]

ALIASES = {  # themes from before 2.4 -> the closest one now (saved choices, schedules and shortcuts keep working)
    "rose": "sakura", "ember": "magma", "forest": "emerald", "frost": "nordic", "borealis": "aurora", "sahara": "saffron",
    "cosmos": "indigo", "velvet": "orchid", "citrus": "saffron", "peony": "sakura", "obsidian": "graphite", "neon": "electric",
    "sage": "matcha", "amber": "saffron", "glacier": "nordic", "mocha": "espresso", "cherry": "crimson", "mint": "lagoon",
    "coral": "sonoma", "plum": "orchid", "tokyo": "synthwave", "polar": "aurora", "jade": "emerald", "slate": "nordic",
    "rust": "magma", "teal": "lagoon", "mauve": "lavender", "olive": "matcha", "moonstone": "nordic", "lofi": "dusk",
    "cathedral": "midnight", "groovy": "sonoma", "nimbus": "nordic",
}

out = {"_doc": "Each theme re-tints the coffee master palette (theme.Tint). hue = surface hue in degrees (null = the original "
       "coffee), sat = saturation multiplier, vivid = how saturated the mid-tone accents get (0-1), ahue = a separate accent "
       "hue (optional), hue2 = second hue for multi-colour wallpapers, wall = the theme's own wallpaper style (walls.py). "
       "Shades keep their lightness, so contrast stays identical.",
       "_aliases": ALIASES}
for key, title, emoji, hue, sat, vivid, ahue, hue2, wall, blurb in T:
    t = {"title": title, "emoji": emoji, "hue": hue, "sat": sat, "vivid": vivid}
    if ahue is not None: t["ahue"] = ahue
    if hue2 is not None: t["hue2"] = hue2
    t.update(wall=wall, blurb=blurb)
    out[key] = t
ART = [  # key, title, emoji, picture, blurb: colours read from the picture (artfx.theme_from), the picture as wallpaper
    ("tahoe", "Tahoe", "🏞️", "tahoe-twilight-mahim", "night-blue lake, pink sky"),
    ("kyoto", "Kyoto", "⛩️", "autumn-advent-vectorystore", "deep navy with warm coral"),
    ("liftoff", "Liftoff", "🚀", "stellar-sojourn-splashylocket", "midnight sky, rocket orange"),
    ("blossom", "Blossom", "🌸", "serene-sakura-lu6y", "dusty pink with cherry red"),
    ("marble", "Marble", "🪨", "marble-maze-lu6y", "teal stone veined with light"),
    ("gravity", "Gravity", "🔴", "glossy-gravity-michael-swengel", "black glass, glossy red"),
    ("drive", "Drive", "🛣️", "lovely-lanes-wallrod", "lavender coast road"),
    ("pixel", "Pixel", "👾", "pixel-pictures-lu6y", "magenta pixel sunset"),
    ("canyon", "Canyon", "🏜️", "moody-mountains-artifex", "violet ranges, sunset orange"),
    ("ultraviolet", "Ultraviolet", "🔮", "gleaming-glass-wallmedia", "liquid purple glass"),
]
for key, title, emoji, art, blurb in ART:
    th = artfx.theme_from(Image.open(os.path.join(artfx.GALLERY_DIR, "thumbs", art + ".jpg")).convert("RGB"), title)
    th.update(emoji=emoji, blurb=blurb, wall="art:" + art, art=art)
    out[key] = th
assert not set(ALIASES) & ({k for k, *_ in T} | {k for k, *_ in ART})
json.dump(out, open(sys.argv[1], "w", encoding="utf-8", newline="\n"), indent=2, ensure_ascii=False)
print(len(T) + len(ART), "themes")
