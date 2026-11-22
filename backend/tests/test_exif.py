"""Run with: python -m unittest discover -s tests (with backend/vendor on PYTHONPATH)."""
import io
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from app import media


def gps_jpeg(latitude_ref="N", longitude_ref="E"):
    image = Image.new("RGB", (32, 24), "blue")
    exif = Image.Exif()
    exif[34853] = {
        1: latitude_ref,
        2: (IFDRational(52), IFDRational(22), IFDRational(3000, 100)),
        3: longitude_ref,
        4: (IFDRational(4), IFDRational(54), IFDRational(0)),
    }
    exif[34665] = {
        36867: "2026:11:22 10:30:00", 34855: 400,
        33434: IFDRational(1, 250), 33437: IFDRational(28, 10),
        42036: "Test 24-70mm f/2.8",
    }
    output = io.BytesIO()
    image.save(output, "JPEG", exif=exif)
    return output.getvalue()


class ExifTests(unittest.TestCase):
    def test_real_jpeg_rationals(self):
        with Image.open(io.BytesIO(gps_jpeg())) as image:
            latitude, longitude = media._parse_exif_gps(image)
            self.assertAlmostEqual(latitude, 52.375)
            self.assertAlmostEqual(longitude, 4.9)
            self.assertEqual(str(media._parse_exif_datetime(image)), "2026-11-22 10:30:00")

    def test_south_west(self):
        with Image.open(io.BytesIO(gps_jpeg("S", "W"))) as image:
            latitude, longitude = media._parse_exif_gps(image)
            self.assertAlmostEqual(latitude, -52.375)
            self.assertAlmostEqual(longitude, -4.9)

    def test_absent_gps(self):
        self.assertEqual(media._parse_exif_gps(Image.new("RGB", (8, 8))), (None, None))

    def test_camera_exif_from_real_jpeg(self):
        with Image.open(io.BytesIO(gps_jpeg())) as image:
            camera = media._parse_exif_camera(image)
            self.assertEqual(camera["iso"], 400)
            self.assertAlmostEqual(camera["exposure_time"], 1 / 250)
            self.assertAlmostEqual(camera["aperture"], 2.8)
            self.assertEqual(camera["lens"], "Test 24-70mm f/2.8")

    def test_camera_exif_missing_or_corrupt(self):
        expected = {"iso": None, "exposure_time": None, "aperture": None, "lens": None}
        self.assertEqual(media._parse_exif_camera(Image.new("RGB", (8, 8))), expected)
        image = Mock()
        image.getexif.side_effect = OSError("Broken EXIF")
        self.assertEqual(media._parse_exif_camera(image), expected)

    def test_camera_invalid_field_does_not_discard_other_fields(self):
        for bad in (0, -1, float("nan"), float("inf"), "bad", IFDRational(0, 0)):
            with self.subTest(value=bad):
                image = Mock()
                image.getexif.return_value = {34855: bad, 33434: bad, 33437: 4.0, 42036: b"Lens\x00"}
                result = media._parse_exif_camera(image)
                self.assertIsNone(result["iso"])
                self.assertIsNone(result["exposure_time"])
                self.assertEqual(result["aperture"], 4.0)
                self.assertEqual(result["lens"], "Lens")

    def test_camera_apex_fallbacks(self):
        image = Mock()
        image.getexif.return_value = {37377: 8, 37378: 4, 34855: (200,)}
        result = media._parse_exif_camera(image)
        self.assertEqual(result["exposure_time"], 1 / 256)
        self.assertEqual(result["aperture"], 4)
        self.assertEqual(result["iso"], 200)

    def test_malformed_gps(self):
        base = {1: "N", 2: (52, 0, 0), 3: "E", 4: (4, 0, 0)}
        for replacement in ({2: (91, 0, 0)}, {4: (181, 0, 0)}, {1: "X"},
                            {2: (52, 60, 0)}, {2: (float("nan"), 0, 0)},
                            {2: (52, 0)}, {4: None}, {2: (IFDRational(0, 0), 0, 0)}):
            with self.subTest(replacement=replacement):
                image = Mock()
                image.getexif.return_value.get_ifd.return_value = base | replacement
                self.assertEqual(media._parse_exif_gps(image), (None, None))

    def test_zero_coordinates_and_byte_references(self):
        image = Mock()
        image.getexif.return_value.get_ifd.return_value = {
            1: b"N\x00", 2: (0, 0, 0), 3: b"E", 4: (0, 0, 0),
        }
        self.assertEqual(media._parse_exif_gps(image), (0, 0))

    def test_corrupt_exif_does_not_raise(self):
        image = Mock()
        image.getexif.side_effect = OSError("Broken EXIF")
        self.assertEqual(media._parse_exif_gps(image), (None, None))

    def test_upload_processing_preserves_gps(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(media, "settings", replace(media.settings, media_root=Path(directory))):
                stored = media.store_image(gps_jpeg(), 1, "gps.jpg")
                self.assertAlmostEqual(stored["latitude"], 52.375)
                self.assertAlmostEqual(stored["longitude"], 4.9)
                self.assertEqual(stored["iso"], 400)
                self.assertAlmostEqual(stored["exposure_time"], 1 / 250)
                self.assertAlmostEqual(stored["aperture"], 2.8)
                self.assertEqual(stored["lens"], "Test 24-70mm f/2.8")
                self.assertTrue(media.absolute_media_path(stored["thumb_key"]).is_file())
                self.assertTrue(media.absolute_media_path(stored["display_key"]).is_file())


if __name__ == "__main__":
    unittest.main()
