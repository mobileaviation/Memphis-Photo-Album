import io
import asyncio
import json
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from fastapi import HTTPException, UploadFile

from app import live_photos, media, videos
from app.models import Notification, Photo
from app.routers import photos as photo_router
import test_live_photos as live_tests


class VideoUploadTests(unittest.TestCase):
    setUp = live_tests.UploadFlowTests.setUp
    tearDown = live_tests.UploadFlowTests.tearDown

    def test_standalone_video_creates_video_not_live_photo(self):
        data = b"test video data"
        stored = {"storage_key": "source.mp4", "display_key": "poster.jpg", "thumb_key": "thumb.jpg", "motion_display_key": "playback.mp4", "original_name": "clip.mp4", "mime_type": "video/mp4", "size_bytes": len(data), "duration_seconds": 12.5}
        files = [UploadFile(file=io.BytesIO(data), filename="clip.MP4")]
        with patch.object(photo_router, "store_video", return_value=stored) as convert:
            result = asyncio.run(photo_router.upload_photos(files, self.album.id, None, self.user, self.db))
        convert.assert_called_once()
        self.assertEqual(result.uploaded, 1)
        self.assertTrue(result.photos[0].is_video)
        self.assertFalse(result.photos[0].is_live_photo)
        self.assertEqual(result.photos[0].duration_seconds, 12.5)
        self.assertEqual(self.db.query(Notification).one().title, "1 new video")

    def test_video_route_requires_current_album_access(self):
        from app.models import User
        photo = Photo(album_id=self.album.id, storage_key="source.mp4", display_key="poster.jpg", thumb_key="thumb.jpg", motion_display_key="playback.mp4", original_name="clip.mp4", mime_type="video/mp4")
        self.db.add(photo)
        self.db.flush()
        outsider = User(username="other-video-user", display_name="Other", password_hash="test", role="viewer", is_active=True)
        with self.assertRaises(HTTPException) as error:
            photo_router.video_display(photo.id, outsider, self.db)
        self.assertEqual(error.exception.status_code, 403)


class VideoMediaTests(unittest.TestCase):
    def test_unknown_formats_and_playlists_are_not_decoded(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(live_photos, "_tool", return_value="unused"), patch.object(live_photos.subprocess, "run") as run:
            for name, data in (("video.m3u8", b"#EXTM3U\nhttps://example.com/test"), ("video.mp4", b"#EXTM3U\nhttps://example.com/test")):
                with self.subTest(name=name), self.assertRaises(media.ImageError):
                    live_photos.convert_video(data, name, Path(directory))
            run.assert_not_called()

    def test_duration_limit_is_validated_before_transcoding(self):
        settings = replace(live_photos.settings, max_video_duration_seconds=600)
        metadata = {"streams": [{"codec_type": "video", "width": 96, "height": 72}], "format": {"duration": 601}}
        with tempfile.TemporaryDirectory() as directory, patch.object(live_photos, "settings", settings), patch.object(live_photos, "_tool", return_value="unused"), patch.object(live_photos.subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(metadata).encode())) as run:
            with self.assertRaisesRegex(media.ImageError, "600 seconds"):
                live_photos.convert_video(b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00", "long.mp4", Path(directory))
            self.assertEqual(run.call_count, 1)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe required")
    def test_supported_containers_generate_playback_and_jpeg_previews(self):
        for extension, codec in (("mp4", "libx264"), ("mov", "libx264"), ("m4v", "libx264"), ("webm", "libvpx-vp9"), ("mkv", "libx264"), ("avi", "mpeg4")):
            with self.subTest(extension=extension), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory)
                source = folder / f"clip.{extension}"
                subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-nostdin", "-f", "lavfi", "-i", "testsrc2=size=96x72:rate=10:duration=0.5", "-c:v", codec, "-pix_fmt", "yuv420p", str(source)], check=True, capture_output=True, timeout=30)
                settings = replace(media.settings, media_root=folder / "media")
                with patch.object(media, "settings", settings), patch.object(videos, "settings", settings), patch.object(live_photos, "settings", settings):
                    stored = videos.store_video(source.read_bytes(), 1, source.name)
                    self.assertTrue(stored["mime_type"].startswith("video/"))
                    self.assertAlmostEqual(stored["duration_seconds"], 0.5, delta=0.11)
                    self.assertEqual(media.absolute_media_path(stored["storage_key"]).read_bytes(), source.read_bytes())
                    for name in ("thumb_key", "display_key"):
                        with Image.open(media.absolute_media_path(stored[name])) as preview:
                            self.assertEqual(preview.format, "JPEG")
                            self.assertEqual(preview.size, (96, 72))
                    probe = subprocess.run([shutil.which("ffprobe"), "-v", "error", "-show_streams", "-of", "json", str(media.absolute_media_path(stored["motion_display_key"]))], check=True, capture_output=True, timeout=15)
                    self.assertEqual(json.loads(probe.stdout)["streams"][0]["codec_name"], "h264")
                    media.delete_photo_files(SimpleNamespace(**stored))
                    self.assertFalse(any(file.is_file() for file in settings.media_root.rglob("*")))


if __name__ == "__main__":
    unittest.main()
