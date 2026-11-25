"""Check generated logo assets and installed-app branding."""
import json
import unittest

from generate_icons import ROOT, SOURCE, make_icon
from PIL import Image, ImageChops


class BrandingTests(unittest.TestCase):
    def test_supplied_source_and_ui_logo_exist(self):
        self.assertTrue(SOURCE.is_file())
        with Image.open(SOURCE) as source:
            self.assertEqual(source.size, (1024, 1024))
        with Image.open(SOURCE.parent / "app-logo.png") as logo:
            self.assertEqual(logo.size, (512, 512))
            self.assertEqual(logo.mode, "RGBA")
            self.assertEqual(logo.getpixel((0, 0))[3], 0)
            self.assertEqual(logo.getpixel((256, 256))[3], 255)

    def test_icon_sizes_and_artwork_match_generator(self):
        icons = ROOT / "frontend/public/icons"
        for name, size, maskable in (("icon-192.png", 192, False), ("icon-512.png", 512, False), ("maskable-512.png", 512, True), ("apple-touch-icon.png", 180, False), ("favicon-32.png", 32, False)):
            with self.subTest(name=name), Image.open(icons / name) as icon:
                self.assertEqual(icon.size, (size, size))
                self.assertEqual(icon.mode, "RGB", "Install icons must be opaque")
                self.assertIsNone(ImageChops.difference(icon, make_icon(size, maskable)).getbbox())
        with Image.open(icons / "favicon.ico") as favicon:
            self.assertEqual(favicon.format, "ICO")

    def test_html_and_install_manifest_branding(self):
        html = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
        self.assertIn("<title>MeMenTos</title>", html)
        self.assertIn('content="MeMenTos"', html)
        self.assertIn('href="/icons/favicon-32.png"', html)
        self.assertNotIn('href="data:image/svg+xml', html)
        self.assertNotIn("MoMeTos", html)
        manifest_path = ROOT / "frontend/dist/manifest.webmanifest"
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], "MeMenTos")
            self.assertEqual(manifest["short_name"], "MeMenTos")
            self.assertTrue(manifest["id"].startswith("/"))
            self.assertTrue(manifest["id"].endswith("/"))
            self.assertEqual(manifest["start_url"], manifest["id"])
            self.assertEqual(manifest["scope"], manifest["id"])
            for icon in manifest["icons"]:
                self.assertFalse(icon["src"].startswith("/"), "Icons must resolve below the manifest")


if __name__ == "__main__":
    unittest.main()
