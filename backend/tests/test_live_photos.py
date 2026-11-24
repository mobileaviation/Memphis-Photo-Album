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
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import live_photos, media
from app.database import Base
from app.models import Album, Photo, User
from app.routers import photos as photo_router


def upload(name):
    return SimpleNamespace(filename=name)


class PairTests(unittest.TestCase):
    def test_matches_still_and_video_in_either_order_ignoring_case(self):
        still, video = upload("IMG_1234.HEIC"), upload("img_1234.MOV")
        pairs, failed = live_photos.pair_uploads([video, still])
        self.assertEqual(pairs, [(still, video)])
        self.assertFalse(failed)

    def test_stills_remain_stills_and_orphan_video_is_standalone(self):
        still = upload("one.jpg")
        video = upload("other.mov")
        pairs, failed = live_photos.pair_uploads([still, video])
        self.assertEqual(pairs, [(still, None), (video, None)])
        self.assertFalse(failed)

    def test_combining_can_be_disabled(self):
        still, video = upload("same.jpg"), upload("same.mov")
        pairs, failed = live_photos.pair_uploads([video, still], combine_live_photos=False)
        self.assertEqual(pairs, [(video, None), (still, None)])
        self.assertFalse(failed)

    def test_duplicate_pair_candidates_are_not_guessed(self):
        for names in (("one.heic", "one.jpg", "one.mov"), ("one.jpg", "one.mov", "one.mp4")):
            with self.subTest(names=names):
                pairs, failed = live_photos.pair_uploads([upload(name) for name in names])
                self.assertFalse(pairs)
                self.assertEqual(len(failed), 3)

    def test_multiple_pairs_keep_still_input_order(self):
        first, second = upload("first.jpg"), upload("second.heic")
        one, two = upload("first.mov"), upload("second.mov")
        pairs, failed = live_photos.pair_uploads([first, two, second, one])
        self.assertEqual(pairs, [(first, one), (second, two)])
        self.assertFalse(failed)


class LiveMediaTests(unittest.TestCase):
    def test_heic_still_generates_previews_and_retains_original(self):
        image = Image.new("RGB", (64, 48), "red")
        exif = Image.Exif()
        exif[34665] = {34855: 200}
        data = io.BytesIO()
        image.save(data, format="HEIF", quality=80, exif=exif)
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(media, "settings", replace(media.settings, media_root=Path(directory))):
                stored = media.store_image(data.getvalue(), 1, "IMG_1234.HEIC")
                self.assertEqual(stored["mime_type"], "image/heic")
                self.assertEqual(stored["iso"], 200)
                self.assertEqual(media.absolute_media_path(stored["storage_key"]).read_bytes(), data.getvalue())
                with Image.open(media.absolute_media_path(stored["display_key"])) as preview:
                    self.assertEqual(preview.format, "JPEG")

    def test_missing_conversion_tool_is_reported(self):
        with patch.object(live_photos.shutil, "which", return_value=None):
            with self.assertRaisesRegex(media.ImageError, "FFmpeg"):
                live_photos.store_motion(b"not-a-video", 1, "test.mov")

    def test_invalid_video_does_not_create_files(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(live_photos, "settings", replace(live_photos.settings, media_root=Path(directory))), patch.object(live_photos, "_tool", return_value="unused"):
                with self.assertRaises(media.ImageError):
                    live_photos.store_motion(b"not-a-real-video", 1, "test.mov")
                self.assertFalse(list(Path(directory).rglob("*")))

    def test_long_or_oversized_videos_are_rejected_before_conversion(self):
        for duration, width, height in ((16, 96, 72), (float("nan"), 96, 72), (1, 10000, 10000)):
            with self.subTest(duration=duration, width=width), tempfile.TemporaryDirectory() as directory:
                metadata = {"streams": [{"codec_type": "video", "width": width, "height": height}], "format": {"duration": duration}}
                result = SimpleNamespace(stdout=json.dumps(metadata).encode())
                with patch.object(live_photos, "settings", replace(live_photos.settings, media_root=Path(directory))), patch.object(live_photos, "_tool", return_value="unused"), patch.object(live_photos.subprocess, "run", return_value=result) as run:
                    with self.assertRaises(media.ImageError):
                        live_photos.store_motion(b"\x00\x00\x00\x18ftypqt  \x00\x00\x00\x00", 1, "long.mov")
                    self.assertEqual(run.call_count, 1)
                    self.assertFalse(list(Path(directory).rglob("*")))

    def test_delete_removes_still_and_both_motion_files(self):
        with tempfile.TemporaryDirectory() as directory:
            keys = {name: name + ".bin" for name in ("storage_key", "display_key", "thumb_key", "motion_storage_key", "motion_display_key")}
            for key in keys.values():
                (Path(directory) / key).write_bytes(b"test")
            with patch.object(media, "settings", replace(media.settings, media_root=Path(directory))):
                media.delete_photo_files(SimpleNamespace(**keys))
                self.assertFalse(list(Path(directory).iterdir()))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/FFprobe required")
    def test_real_mov_is_converted_to_h264_mp4(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "live.mov"
            subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-nostdin", "-f", "lavfi", "-i", "color=c=red:s=64x48:d=0.5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source)], check=True, capture_output=True, timeout=30)
            root = Path(directory) / "media"
            settings = replace(media.settings, media_root=root)
            with patch.object(media, "settings", settings), patch.object(live_photos, "settings", settings):
                stored = live_photos.store_motion(source.read_bytes(), 1, "IMG_1234.MOV")
                converted = media.absolute_media_path(stored["motion_display_key"])
                probe = subprocess.run([shutil.which("ffprobe"), "-v", "error", "-show_streams", "-of", "json", str(converted)], check=True, capture_output=True, timeout=15)
                self.assertEqual(json.loads(probe.stdout)["streams"][0]["codec_name"], "h264")
                self.assertEqual(media.absolute_media_path(stored["motion_storage_key"]).read_bytes(), source.read_bytes())
                self.assertFalse(list(root.glob(".live-import-*")))


class UploadFlowTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.engine = create_engine("sqlite://")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine, expire_on_commit=False)
        self.album = Album(name="Live test", slug="live-test")
        self.db.add(self.album)
        self.db.flush()
        self.user = User(username="live-test", display_name="Uploader", password_hash="test", role="editor", album_id=self.album.id, is_active=True)
        self.db.add(self.user)
        self.db.commit()
        self.settings = replace(media.settings, media_root=Path(self.directory.name))
        data = io.BytesIO()
        Image.new("RGB", (32, 24), "green").save(data, "JPEG")
        self.still = data.getvalue()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        self.directory.cleanup()

    def test_pair_creates_one_photo_and_counts_both_original_sizes(self):
        video = b"video bytes"
        files = [UploadFile(file=io.BytesIO(video), filename="IMG_1.MOV"), UploadFile(file=io.BytesIO(self.still), filename="IMG_1.JPG")]
        motion = {"motion_storage_key": "original.mov", "motion_display_key": "display.mp4", "motion_original_name": "IMG_1.MOV"}
        with patch.object(media, "settings", self.settings), patch.object(photo_router, "store_motion", return_value=motion):
            result = asyncio.run(photo_router.upload_photos(files, self.album.id, None, self.user, self.db))
        self.assertEqual(result.uploaded, 1)
        self.assertFalse(result.failed)
        self.assertTrue(result.photos[0].is_live_photo)
        self.assertEqual(result.photos[0].size_bytes, len(self.still) + len(video))
        self.assertEqual(self.db.query(Photo).count(), 1)
        self.assertTrue(all(file.file.closed for file in files))

    def test_bad_motion_rejects_pair_and_removes_generated_still_files(self):
        files = [UploadFile(file=io.BytesIO(self.still), filename="IMG_1.JPG"), UploadFile(file=io.BytesIO(b"bad"), filename="IMG_1.MOV")]
        with patch.object(media, "settings", self.settings), patch.object(photo_router, "store_motion", side_effect=media.ImageError("Bad motion")):
            result = asyncio.run(photo_router.upload_photos(files, self.album.id, None, self.user, self.db))
        self.assertEqual(result.uploaded, 0)
        self.assertEqual(len(result.failed), 1)
        self.assertFalse(any(file.is_file() for file in Path(self.directory.name).rglob("*")))
        self.assertEqual(self.db.query(Photo).count(), 0)

    def test_motion_routes_enforce_album_scope(self):
        photo = Photo(album_id=self.album.id, storage_key="still", display_key="still", thumb_key="still", original_name="still.jpg", motion_display_key="motion.mp4", motion_storage_key="motion.mov")
        self.db.add(photo)
        self.db.flush()
        outsider = User(username="outsider", display_name="Outsider", password_hash="test", role="viewer", album_id=None, is_active=True)
        for endpoint in (photo_router.photo_motion, photo_router.photo_motion_original):
            with self.assertRaises(HTTPException) as error:
                endpoint(photo.id, outsider, self.db)
            self.assertEqual(error.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
