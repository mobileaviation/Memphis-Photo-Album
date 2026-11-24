"""Image processing and media storage helpers."""
from __future__ import annotations

import io
import math
import random
import re
import uuid
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from .config import settings

Image.MAX_IMAGE_PIXELS = 80_000_000
register_heif_opener()

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF", "HEIF"}
EXT_BY_FORMAT = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
    "GIF": ".gif",
    "BMP": ".bmp",
    "TIFF": ".tif",
    "HEIF": ".heic",
}
MIME_BY_FORMAT = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "GIF": "image/gif",
    "BMP": "image/bmp",
    "TIFF": "image/tiff",
    "HEIF": "image/heic",
}
THUMB_SIZE = (640, 640)
DISPLAY_SIZE = (1920, 1920)


class ImageError(ValueError):
    pass


def _safe_slug(value: str, fallback: str = "image") -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value or "").strip(".-")
    return value[:120] or fallback


def absolute_media_path(key: str) -> Path:
    root = settings.media_root.resolve()
    target = (root / key).resolve()
    if root not in target.parents and target != root:
        raise ValueError("Invalid media path")
    return target


def _flatten(image: Image.Image) -> Image.Image:
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    return image.convert("RGB")


def _parse_exif_datetime(image: Image.Image) -> datetime | None:
    try:
        exif = image.getexif()
        original = exif.get_ifd(34665) if 34665 in exif else {}
        for tag in (36867, 36868, 306):  # DateTimeOriginal, DateTimeDigitized, DateTime
            raw = original.get(tag) or exif.get(tag)
            if raw:
                return datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S")
    except Exception:  # Malformed optional EXIF must not prevent uploads.
        pass
    return None


def _parse_exif_gps(image: Image.Image) -> tuple[float | None, float | None]:
    """Convert EXIF GPS DMS rationals and hemisphere references to WGS84 degrees."""
    try:
        gps = image.getexif().get_ifd(34853)  # GPSInfo IFD

        def coordinate(value, reference, positive: str, negative: str, limit: int) -> float:
            if isinstance(reference, bytes):
                reference = reference.decode("ascii")
            reference = str(reference).strip("\x00 ").upper()
            if reference not in (positive, negative) or len(value) != 3:
                raise ValueError("Invalid GPS coordinate")
            degrees, minutes, seconds = map(float, value)
            if not all(math.isfinite(part) for part in (degrees, minutes, seconds)):
                raise ValueError("Non-finite GPS coordinate")
            if not (0 <= degrees <= limit and 0 <= minutes < 60 and 0 <= seconds < 60):
                raise ValueError("Invalid GPS DMS value")
            result = degrees + minutes / 60 + seconds / 3600
            if result > limit:
                raise ValueError("GPS coordinate out of range")
            return -result if reference == negative else result

        latitude = coordinate(gps[2], gps[1], "N", "S", 90)
        longitude = coordinate(gps[4], gps[3], "E", "W", 180)
        return latitude, longitude
    except Exception:  # Missing/corrupt GPS is optional, not an upload failure.
        return None, None


def _parse_exif_camera(image: Image.Image) -> dict:
    result = {"iso": None, "exposure_time": None, "aperture": None, "lens": None}
    try:
        exif = image.getexif()
        original = exif.get_ifd(34665) if 34665 in exif else {}
    except Exception:
        return result

    def get(tag):
        return original.get(tag, exif.get(tag))

    def positive_number(value):
        try:
            number = float(value)
            return number if math.isfinite(number) and number > 0 else None
        except (TypeError, ValueError, ZeroDivisionError, OverflowError):
            return None

    try:
        sensitivity = get(34855) or get(34867)  # PhotographicSensitivity / ISOSpeed
        if isinstance(sensitivity, (tuple, list)):
            sensitivity = sensitivity[0] if sensitivity else None
        iso = positive_number(sensitivity)
        if iso is not None and iso.is_integer() and iso < 2**31:
            result["iso"] = int(iso)
    except Exception:
        pass

    for field, direct_tag, apex_tag in (("exposure_time", 33434, 37377), ("aperture", 33437, 37378)):
        try:
            value = positive_number(get(direct_tag))
            if value is None and get(apex_tag) is not None:
                apex = float(get(apex_tag))
                if math.isfinite(apex):
                    value = positive_number(2 ** (-apex if field == "exposure_time" else apex / 2))
            result[field] = value
        except Exception:
            pass

    try:
        lens = get(42036)  # LensModel
        if isinstance(lens, bytes):
            lens = lens.decode("utf-8", errors="replace")
        if isinstance(lens, str):
            result["lens"] = lens.replace("\x00", "").strip()[:255] or None
    except Exception:
        pass
    return result


def store_image(data: bytes, album_id: int, original_name: str) -> dict:
    """Validate an uploaded image and write original / display / thumbnail variants."""
    try:
        probe = Image.open(io.BytesIO(data))
        probe.verify()
        image = Image.open(io.BytesIO(data))
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageError("The file is not a readable image.") from exc

    fmt = (image.format or "").upper()
    if fmt not in ALLOWED_FORMATS:
        raise ImageError(f"Unsupported image format: {fmt or 'unknown'}.")

    taken_at = _parse_exif_datetime(image)
    latitude, longitude = _parse_exif_gps(image)
    camera = _parse_exif_camera(image)
    try:
        image = ImageOps.exif_transpose(image)
    except Exception:  # pragma: no cover - corrupt EXIF should not break uploads
        pass

    width, height = image.size
    if width < 2 or height < 2:
        raise ImageError("The image is too small.")

    token = uuid.uuid4().hex
    base = f"album_{album_id}"
    ext = EXT_BY_FORMAT.get(fmt, ".jpg")
    original_key = f"{base}/original/{token}{ext}"
    display_key = f"{base}/display/{token}.jpg"
    thumb_key = f"{base}/thumb/{token}.jpg"

    original_path = absolute_media_path(original_key)
    display_path = absolute_media_path(display_key)
    thumb_path = absolute_media_path(thumb_key)
    for path in (original_path, display_path, thumb_path):
        path.parent.mkdir(parents=True, exist_ok=True)

    try:
        original_path.write_bytes(data)
        display = _flatten(image)
        display.thumbnail(DISPLAY_SIZE, Image.Resampling.LANCZOS)
        display.save(display_path, "JPEG", quality=86, optimize=True, progressive=True)
        thumb = _flatten(image)
        thumb.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
        thumb.save(thumb_path, "JPEG", quality=82, optimize=True, progressive=True)
    except (OSError, ValueError) as error:
        for path in (original_path, display_path, thumb_path):
            path.unlink(missing_ok=True)
        raise ImageError("The image could not be processed.") from error

    return {
        "storage_key": original_key,
        "display_key": display_key,
        "thumb_key": thumb_key,
        "original_name": _safe_slug(original_name, f"photo{ext}"),
        "mime_type": MIME_BY_FORMAT.get(fmt, "image/jpeg"),
        "size_bytes": len(data),
        "width": width,
        "height": height,
        "taken_at": taken_at,
        "latitude": latitude,
        "longitude": longitude,
        **camera,
    }


def delete_photo_files(photo) -> None:
    for key in (photo.storage_key, photo.display_key, photo.thumb_key,
                getattr(photo, "motion_storage_key", None), getattr(photo, "motion_display_key", None)):
        if not key:
            continue
        try:
            path = absolute_media_path(key)
            if path.is_file():
                path.unlink()
        except (OSError, ValueError):
            pass


def delete_album_files(album_id: int) -> None:
    import shutil

    folder = settings.media_root / f"album_{album_id}"
    try:
        if folder.is_dir():
            shutil.rmtree(folder, ignore_errors=True)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Demo artwork generation (seeded once, on an empty database)
# ---------------------------------------------------------------------------
PALETTE = [
    (255, 77, 109),
    (255, 210, 63),
    (61, 220, 151),
    (77, 124, 254),
    (155, 93, 229),
    (255, 140, 66),
    (34, 34, 40),
]
CREAM = (255, 248, 231)


def make_memphis_art(seed: int, width: int = 1440, height: int = 1080) -> bytes:
    """Create a playful geometric composition used for the demo album."""
    rng = random.Random(seed)
    scale = 2
    img = Image.new("RGB", (width * scale, height * scale), CREAM)
    draw = ImageDraw.Draw(img)
    w, h = img.size

    # Dotted grid background patch
    step = 64 * scale
    for y in range(step, h, step):
        for x in range(step, w, step):
            if rng.random() < 0.55:
                r = 2 * scale
                draw.ellipse((x - r, y - r, x + r, y + r), fill=(230, 220, 200))

    def shadow_shape(fn, offset=14 * scale, color=(34, 34, 40)):
        fn(offset, offset, color)
        fn(0, 0, None)

    def blob(cx, cy, rx, ry, color):
        draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=color, outline=(34, 34, 40), width=5 * scale)

    def box(cx, cy, bw, bh, color, radius=28):
        draw.rounded_rectangle(
            (cx - bw, cy - bh, cx + bw, cy + bh),
            radius=radius * scale,
            fill=color,
            outline=(34, 34, 40),
            width=5 * scale,
        )

    def triangle(cx, cy, size, color, rot=0):
        pts = []
        for i in range(3):
            angle = math.radians(rot + i * 120)
            pts.append((cx + math.cos(angle) * size, cy + math.sin(angle) * size))
        draw.polygon(pts, fill=color, outline=(34, 34, 40), width=5 * scale)

    def squiggle(cx, cy, length, amplitude, color, waves=3):
        points = []
        for i in range(120):
            t = i / 119
            x = cx - length / 2 + length * t
            y = cy + math.sin(t * math.pi * 2 * waves) * amplitude
            points.append((x, y))
        draw.line(points, fill=color, width=9 * scale, joint="curve")

    def checker(cx, cy, size, cols, rows):
        colors = [PALETTE[0], PALETTE[1], PALETTE[2], PALETTE[3]]
        for row in range(rows):
            for col in range(cols):
                x0 = cx + col * size
                y0 = cy + row * size
                draw.rectangle(
                    (x0, y0, x0 + size, y0 + size),
                    fill=colors[(row + col) % len(colors)],
                    outline=(34, 34, 40),
                    width=3 * scale,
                )

    def zigzag(cx, cy, length, amplitude, color, peaks=5):
        pts = []
        for i in range(peaks * 2 + 1):
            x = cx - length / 2 + (length / (peaks * 2)) * i
            y = cy + (amplitude if i % 2 else -amplitude)
            pts.append((x, y))
        draw.line(pts, fill=color, width=9 * scale, joint="curve")

    for _ in range(rng.randint(3, 5)):
        kind = rng.choice(["blob", "box", "triangle"])
        cx = rng.randint(int(w * 0.18), int(w * 0.82))
        cy = rng.randint(int(h * 0.2), int(h * 0.8))
        color = rng.choice(PALETTE)
        off = 14 * scale
        if kind == "blob":
            rx, ry = rng.randint(70, 190) * scale, rng.randint(70, 190) * scale
            shadow_shape(lambda dx, dy, c: blob(cx + dx, cy + dy, rx, ry, color if c is None else c), off)
        elif kind == "box":
            bw, bh = rng.randint(70, 200) * scale, rng.randint(60, 170) * scale
            shadow_shape(lambda dx, dy, c: box(cx + dx, cy + dy, bw, bh, color if c is None else c), off)
        else:
            size = rng.randint(90, 200) * scale
            rot = rng.randint(0, 359)
            shadow_shape(lambda dx, dy, c: triangle(cx + dx, cy + dy, size, color if c is None else c, rot), off)

    for _ in range(2):
        squiggle(
            rng.randint(int(w * 0.2), int(w * 0.8)),
            rng.randint(int(h * 0.15), int(h * 0.85)),
            rng.randint(220, 460) * scale,
            rng.randint(12, 30) * scale,
            rng.choice(PALETTE),
            rng.randint(2, 4),
        )
    zigzag(
        rng.randint(int(w * 0.25), int(w * 0.75)),
        rng.randint(int(h * 0.15), int(h * 0.85)),
        rng.randint(240, 420) * scale,
        rng.randint(18, 34) * scale,
        rng.choice(PALETTE),
        rng.randint(3, 5),
    )
    checker(
        rng.randint(int(w * 0.05), int(w * 0.72)),
        rng.randint(int(h * 0.05), int(h * 0.8)),
        rng.randint(18, 26) * scale,
        rng.randint(3, 5),
        rng.randint(3, 4),
    )

    # Confetti
    for _ in range(18):
        x, y = rng.randint(0, w), rng.randint(0, h)
        r = rng.randint(3, 7) * scale
        draw.ellipse((x - r, y - r, x + r, y + r), fill=rng.choice(PALETTE), outline=(34, 34, 40), width=2 * scale)

    img = img.resize((width, height), Image.Resampling.LANCZOS)
    img = img.filter(ImageFilter.SMOOTH)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88, optimize=True)
    return out.getvalue()
