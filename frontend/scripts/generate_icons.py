"""Generate MeMenTos logo/PWA icons from the supplied artwork (never redraw it)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "vendor"))
from PIL import Image, ImageDraw, ImageOps

SOURCE = ROOT / "frontend" / "public" / "branding" / "logo.png"
BACKGROUND = "#1b2030"


def load_logo():
    """Trim this artwork's white outer margin and retain its rounded-square tile."""
    with Image.open(SOURCE) as source:
        image = ImageOps.exif_transpose(source).convert("RGBA")
    # The supplied image has a white surround and a dark rounded-square tile.
    foreground = image.convert("L").point(lambda value: 255 if value < 180 else 0)
    bounds = foreground.getbbox()
    if not bounds:
        raise ValueError("The source image does not contain the expected logo artwork")
    image = image.crop(bounds)
    scale = 3
    mask = Image.new("L", (image.width * scale, image.height * scale), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius=round(min(mask.size) * 0.25), fill=255)
    image.putalpha(mask.resize(image.size, Image.Resampling.LANCZOS))
    return image


def make_icon(size, maskable=False):
    image = Image.new("RGB", (size, size), BACKGROUND)
    # Shrink the tile in the maskable version to keep its film-ribbon artwork
    # inside Android's central safe area, with a full-bleed opaque background.
    artwork_size = round(size * 0.8) if maskable else size
    logo = load_logo().resize((artwork_size, artwork_size), Image.Resampling.LANCZOS)
    offset = (size - artwork_size) // 2
    image.paste(logo, (offset, offset), logo)
    return image


if __name__ == "__main__":
    target = ROOT / "frontend" / "public" / "icons"
    target.mkdir(parents=True, exist_ok=True)
    load_logo().resize((512, 512), Image.Resampling.LANCZOS).save(SOURCE.parent / "app-logo.png", optimize=True)
    for filename, size, maskable in (
        ("icon-192.png", 192, False), ("icon-512.png", 512, False),
        ("maskable-512.png", 512, True), ("apple-touch-icon.png", 180, False),
    ):
        make_icon(size, maskable).save(target / filename, optimize=True)
    make_icon(32).save(target / "favicon-32.png", optimize=True)
    make_icon(48).save(target / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
