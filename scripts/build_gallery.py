"""Build the Artwork gallery (maintainer tool, not shipped behaviour).

    python build_gallery.py <folder of wallpapers> <upload folder>

Wallpaper files are named "<Title>_by_<Artist>[ (n)|_n].<ext>" (as the Wallpaperz app saves them). Writes
assets/wallpaper/gallery/gallery.json and a 16:9 thumbnail for each, and copies the originals to <upload folder>
under clean names, ready to attach to the GitHub release that Studio downloads them from."""
import json, os, re, shutil, sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "assets", "wallpaper", "gallery")
RELEASE = "artwork-1"
URL = f"https://github.com/Alrayyanumar56/espresso-mac-rice/releases/download/{RELEASE}/"

def parse(fn):
    stem, ext = os.path.splitext(fn)
    title, _, artist = stem.partition("_by_")
    n = re.search(r"(?:\s*\((\d+)\)|_(\d+))$", artist)
    num = n and (n[1] or n[2])
    artist = artist[:n.start()] if n else artist
    if num and n[2]:                      # "_2" = the second picture of a set; "(1)" is just a duplicate download
        title += f" {num}"
    return title.strip(), artist.strip() or "Unknown", ext.lower()

def main(src, up):
    os.makedirs(os.path.join(OUT, "thumbs"), exist_ok=True)
    os.makedirs(up, exist_ok=True)
    items, seen = [], set()
    for fn in sorted(os.listdir(src)):
        if not fn.lower().endswith((".png", ".jpg", ".jpeg")):
            continue
        title, artist, ext = parse(fn)
        slug = re.sub(r"[^a-z0-9]+", "-", f"{title} {artist}".lower()).strip("-")
        if slug in seen:
            continue
        seen.add(slug)
        im = Image.open(os.path.join(src, fn)).convert("RGB")
        w, h = im.size
        ch = round(w * 9 / 16)
        im.crop((0, (h - ch) // 2, w, (h - ch) // 2 + ch)).resize((480, 270), Image.LANCZOS) \
          .save(os.path.join(OUT, "thumbs", slug + ".jpg"), quality=84, optimize=True)
        shutil.copy2(os.path.join(src, fn), os.path.join(up, slug + ext))
        items.append({"id": slug, "title": title, "artist": artist, "file": slug + ext, "size": [w, h],
                      "bytes": os.path.getsize(os.path.join(src, fn))})
    json.dump({"_doc": "Artwork gallery: 8K wallpapers by the credited artists (free Wallpaperz pack). Studio shows the "
                       "thumbnails and downloads an original from base_url only when it is picked.",
               "base_url": URL, "items": items}, open(os.path.join(OUT, "gallery.json"), "w", encoding="utf-8"), indent=1)
    print(len(items), "pictures")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
