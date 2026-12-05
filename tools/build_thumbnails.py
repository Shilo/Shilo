"""Crops project screenshots into 800x450 tiles in assets/.

    pip install pillow
    python tools/build_thumbnails.py [path/to/sources]

Sources default to ../assets-src (the Portfolio folder keeps them out of this repo).
Run locally whenever a screenshot changes. Not part of the daily Action.
"""
import sys
from pathlib import Path

from PIL import Image, ImageSequence

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "assets-src"
OUT = ROOT / "assets"
SIZE = (800, 450)

# name -> (crop focus x, crop focus y, format). Focus 0 = left/top, 1 = right/bottom.
# JPEG for busy screenshots (small files), PNG for flat UI with few colors.
STILLS = {
    "pixeldoll": (0.0, 0.6, "jpg"),
    "pixiful": (0.5, 0.3, "png"),
    "colorfetti": (0.5, 0.5, "jpg"),
}


def still(name, fx, fy, fmt):
    im = Image.open(SRC / f"{name}.png").convert("RGB")
    tw, th = SIZE
    scale = max(tw / im.width, th / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    left, top = round((im.width - tw) * fx), round((im.height - th) * fy)
    im = im.crop((left, top, left + tw, top + th))
    if fmt == "jpg":
        im.save(OUT / f"{name}.jpg", quality=84, optimize=True, progressive=True)
    else:
        im.save(OUT / f"{name}.png", optimize=True)


def pixel_gif(name, scale=7):
    """Centers a small pixel-art GIF on a transparent card, scaled with nearest neighbour."""
    src = Image.open(SRC / f"{name}.gif")
    frames, durations = [], []
    for f in ImageSequence.Iterator(src):
        durations.append(f.info.get("duration", 100))
        f = f.convert("RGBA")
        card = Image.new("RGBA", SIZE, (0, 0, 0, 0))
        big = f.resize((f.width * scale, f.height * scale), Image.NEAREST)
        card.alpha_composite(big, ((SIZE[0] - big.width) // 2, (SIZE[1] - big.height) // 2))
        # Palette with index 255 reserved for transparency.
        p = card.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT)
        alpha = card.getchannel("A").point(lambda a: 255 if a < 128 else 0)
        p.paste(255, mask=alpha)
        frames.append(p)
    frames[0].save(OUT / f"{name}.gif", save_all=True, append_images=frames[1:], duration=durations,
                   loop=0, disposal=2, transparency=255, optimize=False)


if __name__ == "__main__":
    for n, (fx, fy, fmt) in STILLS.items():
        still(n, fx, fy, fmt)
    pixel_gif("pip")
    print("thumbnails built from", SRC)
