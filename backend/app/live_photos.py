"""Import exported Apple Live Photo still/video pairs without trusting filenames as media types."""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from .config import settings
from .media import ImageError, _safe_slug, absolute_media_path

MOTION_EXTENSIONS = {".mov", ".mp4"}
VIDEO_FORMATS = {
    ".mov": ("mov", "video/quicktime"), ".mp4": ("mov", "video/mp4"), ".m4v": ("mov", "video/mp4"),
    ".webm": ("matroska", "video/webm"), ".mkv": ("matroska", "video/x-matroska"), ".avi": ("avi", "video/x-msvideo"),
}


def is_video_upload(upload) -> bool:
    return Path(upload.filename or "").suffix.lower() in VIDEO_FORMATS


def upload_stem(name: str) -> str:
    return Path(name.replace("\\", "/")).stem.casefold()


def pair_uploads(files, combine_live_photos: bool = True) -> tuple[list[tuple], list[dict]]:
    """Pair only an unambiguous still + video with the same case-insensitive stem."""
    if not combine_live_photos:
        return [(upload, None) for upload in files], []
    images = {}
    videos = {}
    for upload in files:
        name = upload.filename or "photo"
        group = videos if is_video_upload(upload) else images
        group.setdefault(upload_stem(name), []).append(upload)
    pairs, failed, used, rejected, matches_by_image = [], [], set(), set(), {}
    for image in files:
        name = image.filename or "photo"
        if is_video_upload(image):
            continue
        stem = upload_stem(name)
        matches = [video for video in videos.get(stem, []) if Path(video.filename or "").suffix.lower() in MOTION_EXTENSIONS]
        if matches and (len(matches) != 1 or len(images[stem]) != 1):
            failed.append({"name": name, "error": "Ambiguous Live Photo pair. Select one still image and one matching video."})
            rejected.add(id(image))
            for video in matches:
                if id(video) not in rejected:
                    rejected.add(id(video))
                    failed.append({"name": video.filename, "error": "Ambiguous Live Photo pair. Select one still image and one matching video."})
            continue
        matches_by_image[id(image)] = matches[0] if matches else None
        if matches:
            used.add(id(matches[0]))
    for upload in files:
        if id(upload) not in used and id(upload) not in rejected:
            pairs.append((upload, matches_by_image.get(id(upload))))
    return pairs, failed


def _tool(name: str) -> str:
    configured = os.getenv(name.upper() + "_PATH")
    executable = shutil.which(configured or name)
    if not executable:
        raise ImageError("Videos and Live Photos require FFmpeg and FFprobe on the server.")
    return executable


def convert_video(data: bytes, original_name: str, directory: Path, *, live_photo: bool = False) -> tuple[Path, float]:
    """Decode only explicitly supported containers; never playlists or network URLs."""
    ffmpeg, ffprobe = _tool("ffmpeg"), _tool("ffprobe")
    ext = Path(original_name).suffix.lower()
    if ext not in VIDEO_FORMATS:
        raise ImageError("Unsupported video format. Use MP4, MOV, M4V, WEBM, MKV or AVI.")
    container = VIDEO_FORMATS[ext][0]
    valid_header = (container == "mov" and data[4:8] == b"ftyp") or (container == "matroska" and data[:4] == b"\x1aE\xdf\xa3") or (container == "avi" and data[:4] == b"RIFF" and data[8:12] == b"AVI ")
    if len(data) < 12 or not valid_header:
        raise ImageError("The Live Photo video is not a readable MOV or MP4 file." if live_photo else "The file is not a readable video.")
    max_duration = 15 if live_photo else settings.max_video_duration_seconds
    source = directory / f"source{ext}"
    converted = directory / "display.mp4"
    try:
        source.write_bytes(data)
        probe = subprocess.run([
                ffprobe, "-v", "error", "-protocol_whitelist", "file,pipe", "-f", container,
                "-show_streams", "-show_format", "-of", "json", str(source),
        ], capture_output=True, timeout=15, check=True)
        metadata = json.loads(probe.stdout)
        video = next((stream for stream in metadata.get("streams", []) if stream.get("codec_type") == "video" and not stream.get("disposition", {}).get("attached_pic")), None)
        duration = float(metadata.get("format", {}).get("duration", 0))
        if not video or not math.isfinite(duration) or not 0 < duration <= max_duration:
            raise ImageError("Live Photo videos must be no longer than 15 seconds." if live_photo else f"Videos must be no longer than {max_duration} seconds.")
        width, height = int(video.get("width", 0)), int(video.get("height", 0))
        if width < 2 or height < 2 or width * height > 16_777_216:
            raise ImageError("The Live Photo video dimensions are not supported." if live_photo else "The video dimensions are not supported.")
        subprocess.run([
                ffmpeg, "-v", "error", "-nostdin", "-y", "-protocol_whitelist", "file,pipe", "-f", container, "-threads", "2", "-i", str(source),
                "-map", "0:v:0", "-map", "0:a:0?", "-t", str(max_duration), "-map_metadata", "-1", "-map_chapters", "-1",
                "-vf", "scale=w='min(1920,iw)':h='min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
                "-r", "30", "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-pix_fmt", "yuv420p", "-threads", "2",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(converted),
        ], capture_output=True, timeout=90 if live_photo else 600, check=True)
    except ImageError:
        raise
    except (subprocess.SubprocessError, OSError, ValueError, TypeError) as error:
        raise ImageError("The Live Photo video could not be processed." if live_photo else "The video could not be processed.") from error
    return converted, duration


def store_motion(data: bytes, album_id: int, original_name: str) -> dict:
    """Validate a short MOV/MP4 and create a browser-compatible H.264/AAC rendition."""
    settings.media_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".live-import-", dir=settings.media_root) as directory:
        converted, _ = convert_video(data, original_name, Path(directory), live_photo=True)
        token = uuid.uuid4().hex
        ext = Path(original_name).suffix.lower()
        original_key = f"album_{album_id}/motion-original/{token}{ext}"
        display_key = f"album_{album_id}/motion/{token}.mp4"
        original_path, display_path = absolute_media_path(original_key), absolute_media_path(display_key)
        original_path.parent.mkdir(parents=True, exist_ok=True)
        display_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            original_path.write_bytes(data)
            shutil.copyfile(converted, display_path)
        except OSError:
            original_path.unlink(missing_ok=True)
            display_path.unlink(missing_ok=True)
            raise
    return {
        "motion_storage_key": original_key, "motion_display_key": display_key,
        "motion_original_name": _safe_slug(original_name, f"live-photo{ext}"),
    }
