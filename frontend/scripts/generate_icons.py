"""Generate opaque PWA icons: python frontend/scripts/generate_icons.py."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "vendor"))
from PIL import Image, ImageDraw


def make_icon(size, maskable=False):
    scale = 3
    image = Image.new("RGB", (size * scale, size * scale), "#fff8e7")
    draw = ImageDraw.Draw(image)
    # Keep the maskable artwork inside the central 80% safe circle.
    inset = 0.24 if maskable else 0.13
    unit = size * scale
    def box(values):
        return tuple(round((inset + value * (1 - 2 * inset)) * unit) for value in values)
    stroke = max(2, round(unit * 0.025))
    draw.rounded_rectangle(box((0, 0, 1, 1)), radius=unit * 0.13, fill="#fffdf7", outline="#1b1b1f", width=stroke)
    draw.ellipse(box((0.13, 0.13, 0.73, 0.73)), fill="#ff4d6d", outline="#1b1b1f", width=stroke)
    draw.polygon([box((0.42, 0.84)), box((0.75, 0.35)), box((0.91, 0.86))], fill="#3ddc97", outline="#1b1b1f", width=stroke)
    draw.line([box((0.1, 0.84)), box((0.24, 0.91)), box((0.37, 0.79)), box((0.51, 0.9))], fill="#ffd23f", width=stroke * 2)
    return image.resize((size, size), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    target = ROOT / "frontend" / "public" / "icons"
    target.mkdir(parents=True, exist_ok=True)
    for filename, size, maskable in (
        ("icon-192.png", 192, False), ("icon-512.png", 512, False),
        ("maskable-512.png", 512, True), ("apple-touch-icon.png", 180, False),
    ):
        make_icon(size, maskable).save(target / filename, optimize=True)
