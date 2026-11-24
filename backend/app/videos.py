"""Standalone video imports with private originals, MP4 playback and JPEG previews."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from PIL import Image

from .config import settings
from .live_photos import VIDEO_FORMATS, _tool, convert_video
from .media import ImageError, THUMB_SIZE, _safe_slug, absolute_media_path


def store_video(data: bytes, album_id: int, original_name: str) -> dict:
    settings.media_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".video-import-", dir=settings.media_root) as directory:
        folder = Path(directory)
        converted, duration = convert_video(data, original_name, folder)
        poster = folder / "poster.jpg"
        thumb = folder / "thumb.jpg"
        try:
            subprocess.run([
                _tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(converted),
                "-frames:v", "1", "-q:v", "2", str(poster),
            ], capture_output=True, check=True, timeout=30)
            with Image.open(poster) as image:
                width, height = image.size
                image.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
                image.convert("RGB").save(thumb, "JPEG", quality=82, optimize=True)
        except (OSError, subprocess.SubprocessError) as error:
            raise ImageError("The video preview could not be generated.") from error

        token = uuid.uuid4().hex
        ext = Path(original_name).suffix.lower()
        keys = {
            "storage_key": f"album_{album_id}/original/{token}{ext}",
            "motion_display_key": f"album_{album_id}/video/{token}.mp4",
            "display_key": f"album_{album_id}/display/{token}.jpg",
            "thumb_key": f"album_{album_id}/thumb/{token}.jpg",
        }
        written = []
        try:
            for field, source in (("storage_key", None), ("motion_display_key", converted), ("display_key", poster), ("thumb_key", thumb)):
                target = absolute_media_path(keys[field])
                target.parent.mkdir(parents=True, exist_ok=True)
                written.append(target)
                if source is None:
                    target.write_bytes(data)
                else:
                    shutil.copyfile(source, target)
        except OSError:
            for target in written:
                target.unlink(missing_ok=True)
            raise
    return {
        **keys, "original_name": _safe_slug(original_name, f"video{ext}"), "mime_type": VIDEO_FORMATS[ext][1],
        "size_bytes": len(data), "width": width, "height": height, "duration_seconds": duration,
    }
