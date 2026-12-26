"""Build screenshots/splash.png - the start-up splash of the one-file binaries (PyInstaller --splash).

    python scripts/make_splash.py            # rewrites screenshots/splash.png

It crops the wordmark out of screenshots/logo.png and sets it on a dark card with the tagline, the UPI id
(which must stay visible) and a "starting" line. Pillow is already a dependency of the app.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO = os.path.join(ROOT, "screenshots", "logo.png")
OUT = os.path.join(ROOT, "screenshots", "splash.png")
SIZE = (640, 300)
BG, FG, DIM, GREEN = (13, 17, 23), (230, 237, 243), (139, 148, 158), (139, 255, 123)
WORDMARK_BOX = (140, 352, 690, 500)      # emblem + "PKScreener" + tagline inside logo.png


def _font(size, bold=False):
    for name in (("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), "Arial Bold.ttf" if bold else "Arial.ttf",
                 "arialbd.ttf" if bold else "arial.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:       # older Pillow: fixed-size bitmap font
        return ImageFont.load_default()


def build(out=OUT):
    card = Image.new("RGB", SIZE, BG)
    draw = ImageDraw.Draw(card)
    draw.rectangle([0, 0, SIZE[0] - 1, SIZE[1] - 1], outline=GREEN, width=2)
    mark = Image.open(LOGO).convert("RGB").crop(WORDMARK_BOX)
    scale = (SIZE[0] - 80) / mark.width
    mark = mark.resize((int(mark.width * scale), int(mark.height * scale)), Image.LANCZOS)
    card.paste(mark, ((SIZE[0] - mark.width) // 2, 40))
    y = 40 + mark.height + 22

    def centred(text, font, fill, y):
        w = draw.textlength(text, font=font)
        draw.text(((SIZE[0] - w) / 2, y), text, font=font, fill=fill)

    centred("Starting PKScreener \u2026 please wait", _font(20, True), FG, y)
    centred("Loading the screener engine, data tools and menus", _font(14), DIM, y + 32)
    centred("MADE IN INDIA   \u2022   UPI: PKScreener@APL", _font(13), GREEN, SIZE[1] - 34)
    card.save(out, optimize=True)
    return out


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else OUT))
