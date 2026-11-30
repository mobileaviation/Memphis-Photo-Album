import io
import json
import os
import ssl
import tempfile
import threading
import unittest
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from unittest.mock import patch

from PIL import Image
from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app import media, piwigo_import as importer
from app.database import Base
from app.deps import require_admin
from app.models import Album, Category, Photo, PiwigoCategoryMap, PiwigoImportJob, PiwigoMediaMap, User, FaceScan
from app.piwigo_client import PiwigoClient, PiwigoError, PiwigoFileError, _PinnedHTTP, _PinnedHTTPS, normalize_source, plain_text, resolve_address
from app.routers import piwigo as routes
from app.serializers import photo_out


CATEGORIES = [
    {"id": 1, "parent_id": None, "name": "Trips", "description": "Travel", "count": 1, "order": 0},
    {"id": 2, "parent_id": 1, "name": "Beach", "description": "Sand", "count": 1, "order": 1},
    {"id": 3, "parent_id": None, "name": "Not selected", "description": "", "count": 1, "order": 2},
]


def jpeg():
    output = io.BytesIO()
    exif = Image.Exif()
    exif[34665] = {34855: 200}
    Image.new("RGB", (32, 24), "blue").save(output, "JPEG", exif=exif)
    return output.getvalue()


class ClientSecurityTests(unittest.TestCase):
    def test_source_normalization_and_unsafe_urls(self):
        self.assertEqual(normalize_source("https://EXAMPLE.com/piwigo/ws.php"), "https://example.com/piwigo/")
        for value in ("file:///etc/passwd", "https://user:password@example.com/", "https://example.com/?category=1", "https://example.com/#fragment", "https://example.com/\n"):
            with self.subTest(value=value), self.assertRaises(PiwigoError):
                normalize_source(value)

    def test_private_addresses_require_explicit_trust_and_metadata_is_always_blocked(self):
        with patch.dict(os.environ, {"PIWIGO_ALLOWED_HOSTS": "", "PIWIGO_MEDIA_HOSTS": ""}):
            with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 80))]):
                with self.assertRaises(PiwigoError):
                    resolve_address("gallery.test", 80)
            with patch.dict(os.environ, {"PIWIGO_ALLOWED_HOSTS": "gallery.test"}):
                with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 80))]):
                    self.assertEqual(resolve_address("gallery.test", 80), "127.0.0.1")
                for address in ("169.254.169.254", "100.100.100.200", "168.63.129.16", "fd00:ec2::254"):
                    with self.subTest(address=address), patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", (address, 80))]):
                        with self.assertRaises(PiwigoError):
                            resolve_address("gallery.test", 80)

    def test_mixed_public_private_dns_is_rejected(self):
        with patch.dict(os.environ, {"PIWIGO_ALLOWED_HOSTS": "", "PIWIGO_MEDIA_HOSTS": ""}), patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443)), (2, 1, 6, "", ("10.0.0.1", 443))]):
            with self.assertRaises(PiwigoError):
                resolve_address("gallery.test", 443)

    def test_category_selection_deduplicates_overlaps_and_rejects_cycles(self):
        selected = importer.select_categories(CATEGORIES, [1, 2], True)
        self.assertEqual([item["id"] for item in selected], [1, 2])
        self.assertEqual([item["depth"] for item in selected], [0, 1])
        self.assertEqual([item["id"] for item in importer.select_categories(CATEGORIES, [2, 3], False)], [2, 3])
        with self.assertRaises(PiwigoError):
            importer.select_categories(CATEGORIES, [999], False)
        cyclic = [dict(CATEGORIES[0], parent_id=2), CATEGORIES[1]]
        with self.assertRaises(PiwigoError):
            importer.select_categories(cyclic, [1, 2], True)

    def test_only_read_only_api_operations_are_implemented(self):
        with self.assertRaises(PiwigoError):
            PiwigoClient("https://example.com/").api("pwg.images.delete")
        viewer = User(role="viewer")
        with self.assertRaises(HTTPException) as error:
            require_admin(viewer)
        self.assertEqual(error.exception.status_code, 403)
        for route in routes.router.routes:
            self.assertTrue(any(dependency.call is require_admin for dependency in route.dependant.dependencies))

    def test_plain_text_metadata_and_dates(self):
        self.assertEqual(plain_text('<b>Trips &amp; friends</b><script>alert(1)</script>', 140), "Trips & friends")
        self.assertEqual(str(importer.parse_taken_at("2020-06-01 12:30:00")), "2020-06-01 12:30:00")
        self.assertIsNone(importer.parse_taken_at("0000-00-00 00:00:00"))

    def test_source_author_prefers_photographer_and_sanitizes_credit(self):
        client = PiwigoClient("https://example.com/")
        with patch.object(client, "api") as api:
            self.assertEqual(importer.source_author(
                {"author": "<b>Jane &amp; John</b><script>bad()</script>", "added_by": 7}, client, {}
            ), "Jane & John")
            api.assert_not_called()
        self.assertEqual(len(importer.source_author({"author": "x" * 300}, client, {})), 255)

    def test_source_author_looks_up_uploader_once_and_checks_id(self):
        client = PiwigoClient("https://example.com/")
        cache = {}
        with patch.object(client, "api", return_value={"users": [{"id": 7, "username": "<b>Original uploader</b>"}]}) as api:
            for _ in range(2):
                self.assertEqual(importer.source_author({"author": " ", "added_by": "7"}, client, cache), "Original uploader")
            api.assert_called_once_with("pwg.users.getList", user_id=7, display="username", per_page=1, page=0)
        with patch.object(client, "api", return_value={"users": [{"id": 8, "username": "Wrong person"}]}):
            self.assertIsNone(importer.source_author({"added_by": 7}, client, {}))

    def test_unavailable_uploader_lookup_is_optional_and_cached(self):
        client = PiwigoClient("https://example.com/")
        cache = {}
        with patch.object(client, "api", side_effect=PiwigoError("Access denied")) as api:
            for _ in range(2):
                self.assertIsNone(importer.source_author({"added_by": 7}, client, cache))
            api.assert_called_once()
        for value in (None, "unknown", 0, -1):
            self.assertIsNone(importer.source_author({"added_by": value}, client, {}))

    def test_pagination_honors_server_page_size_and_detects_repeated_pages(self):
        client = PiwigoClient("https://example.com/")
        with patch.object(client, "api", side_effect=[{"images": [{"id": 1}], "paging": {"total_count": 2}}, {"images": [{"id": 2}], "paging": {"total_count": 2}}]):
            self.assertEqual(list(client.images(1)), [1, 2])
        with patch.object(client, "api", return_value={"images": [{"id": 1}], "paging": {"total_count": 200}}):
            with self.assertRaises(PiwigoError):
                list(client.images(1))

    def test_socket_uses_validated_ip_while_http_host_stays_original(self):
        connection = _PinnedHTTP("gallery.example", 80, "93.184.216.34")
        with patch("socket.create_connection") as create:
            connection.connect()
            create.assert_called_once_with(("93.184.216.34", 80), 20)
        self.assertEqual(connection.host, "gallery.example")

    def test_https_augments_ca_trust_without_disabling_verification(self):
        import certifi
        with patch("app.piwigo_client.certifi.where", return_value=certifi.where()) as bundle:
            connection = _PinnedHTTPS("gallery.example", 443, "93.184.216.34")
        bundle.assert_called_once()
        self.assertEqual(connection._context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(connection._context.check_hostname)

    def test_source_sessions_are_bound_to_the_administrator_and_single_job(self):
        client = PiwigoClient("https://example.com/")
        token = importer.remember_connection(987654, client)
        with self.assertRaises(PiwigoError):
            importer.claim_connection(token, 987655)
        connection = importer.claim_connection(token, 987654)
        with self.assertRaises(PiwigoError):
            importer.claim_connection(token, 987654)
        importer.release_connection(connection)
        connection.expires = 0
        with self.assertRaises(PiwigoError):
            importer.claim_connection(token, 987654)


class PiwigoHTTPTests(unittest.TestCase):
    def setUp(self):
        image = jpeg()
        self.methods = []
        self.seen_cookies = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                params = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
                method = params.get("method", [""])[0]
                outer.methods.append(method)
                outer.seen_cookies.append(self.headers.get("Cookie", ""))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                if method == "pwg.session.login":
                    self.send_header("Set-Cookie", "pwg_id=test-session; Path=/; HttpOnly")
                    result = True
                elif method == "pwg.categories.getList":
                    result = {"categories": [{"id": 1, "name": "<b>Trips</b>", "uppercats": "1", "nb_images": 1}]}
                else:
                    result = {}
                self.end_headers()
                self.wfile.write(json.dumps({"stat": "ok", "result": result}).encode())

            def do_GET(self):
                outer.seen_cookies.append(self.headers.get("Cookie", ""))
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(image)))
                    self.end_headers()
                    self.wfile.write(image)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/"
        self.env = patch.dict(os.environ, {"PIWIGO_ALLOWED_HOSTS": "127.0.0.1", "PIWIGO_MEDIA_HOSTS": ""})
        self.env.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.env.stop()

    def test_api_login_cookie_and_original_download(self):
        client = PiwigoClient(self.url)
        categories = client.connect("reader", "not-persisted-password")
        self.assertEqual(categories[0]["name"], "Trips")
        self.assertEqual(client.download(self.url + "original.jpg", 1024 * 1024), jpeg())
        self.assertIn("pwg_id=test-session", self.seen_cookies[-1])
        self.assertNotIn("not-persisted-password", repr(vars(client)))
        self.assertEqual(self.methods, ["pwg.session.login", "pwg.categories.getList"])

    def test_oversized_files_and_unsafe_redirects(self):
        client = PiwigoClient(self.url)
        with self.assertRaises(PiwigoFileError):
            client.download(self.url + "original.jpg", 1)
        with self.assertRaises(PiwigoError):
            client.download(self.url + "redirect", 1024 * 1024)

    def test_cookies_are_not_forwarded_to_an_allowed_different_origin(self):
        other = ThreadingHTTPServer(("127.0.0.1", 0), self.server.RequestHandlerClass)
        thread = threading.Thread(target=other.serve_forever, daemon=True)
        thread.start()
        try:
            client = PiwigoClient(self.url)
            client.connect("reader", "not-persisted-password")
            with patch.dict(os.environ, {"PIWIGO_MEDIA_HOSTS": "127.0.0.1"}):
                client.download(f"http://127.0.0.1:{other.server_port}/original.jpg", 1024 * 1024)
            self.assertEqual(self.seen_cookies[-1], "")
        finally:
            other.shutdown()
            other.server_close()
            thread.join(timeout=2)


class MemoryClient:
    base_url = "https://gallery.example/piwigo/"
    source_key = "a" * 64
    categories = CATEGORIES

    def __init__(self):
        self.downloads = 0
        self.before_download = None

    def images(self, category_id, checkpoint_callback=None):
        if checkpoint_callback:
            checkpoint_callback()
        return iter({1: [101], 2: [101, 102], 3: [103]}[category_id])

    def api(self, method, image_id, **kwargs):
        return {"id": image_id, "file": f"photo-{image_id}.jpg", "name": f"<b>Title {image_id}</b>", "comment": "A <em>description</em>", "tags": [{"name": "Travel"}], "date_creation": "2020-06-01 12:30:00", "element_url": self.base_url + f"photo-{image_id}.jpg"}

    def download(self, url, limit):
        self.downloads += 1
        if self.before_download:
            self.before_download()
        return jpeg()


class ImportJobTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        folder = Path(self.directory.name)
        self.engine = create_engine(f"sqlite:///{folder / 'test.sqlite'}")
        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        self.db = self.sessions()
        self.album = Album(name="Destination", slug="destination")
        self.db.add(self.album)
        self.db.flush()
        self.admin = User(username="import-admin", display_name="Admin", role="admin", is_active=True, password_hash="test")
        self.db.add(self.admin)
        self.db.commit()
        self.client = MemoryClient()
        self.settings = replace(media.settings, media_root=folder / "media")
        self.patches = [patch.object(importer, "SessionLocal", self.sessions), patch.object(importer, "settings", self.settings), patch.object(media, "settings", self.settings)]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.db.close()
        self.engine.dispose()
        self.directory.cleanup()

    def job(self, **values):
        job = PiwigoImportJob(user_id=self.admin.id, album_id=self.album.id, source_url=self.client.base_url, category_ids="[1,2]", categories_total=2, notify_users=False, **values)
        self.db.add(job)
        self.db.commit()
        return job

    def run_job(self, job):
        connection = importer.Connection(self.admin.id, self.client, 99999999999, busy=True)
        importer.run_import(job.id, connection)
        self.db.expire_all()
        self.assertFalse(connection.busy)
        return self.db.get(PiwigoImportJob, job.id)

    def test_import_hierarchy_metadata_exif_and_multi_category_membership(self):
        job = self.run_job(self.job())
        self.assertEqual(job.status, "completed")
        self.assertEqual((job.categories_done, job.items_total, job.imported), (2, 3, 3))
        root = self.db.query(Category).filter_by(name="Trips").one()
        child = self.db.query(Category).filter_by(name="Beach").one()
        self.assertEqual(child.parent_id, root.id)
        photos = self.db.query(Photo).order_by(Photo.id).all()
        self.assertEqual(photos[0].iso, 200)
        self.assertEqual(photos[0].title, "Title 101")
        self.assertEqual(photos[0].description, "A description")
        self.assertEqual(photos[0].tags, "Travel")
        self.assertEqual(str(photos[0].taken_at), "2020-06-01 12:30:00")
        self.assertEqual(self.db.query(PiwigoMediaMap).count(), 3)

    def test_retry_skips_completed_items_and_preserves_local_edits(self):
        self.run_job(self.job())
        photo = self.db.query(Photo).first()
        photo.title = "Local title"
        root = self.db.query(Category).filter_by(name="Trips").one()
        root.name = "Local category"
        self.db.commit()
        downloads = self.client.downloads
        job = self.run_job(self.job())
        self.assertEqual((job.imported, job.skipped), (0, 3))
        self.assertEqual(self.client.downloads, downloads)
        self.assertEqual(self.db.query(Photo).count(), 3)
        self.assertEqual(self.db.get(Photo, photo.id).title, "Local title")
        self.assertEqual(self.db.query(PiwigoCategoryMap).count(), 2)
        self.assertEqual(self.db.get(Category, root.id).name, "Local category")

    def test_import_preserves_author_credit_without_changing_local_uploader(self):
        original_api = self.client.api
        def api(*args, **kwargs):
            return dict(original_api(*args, **kwargs), author="<b>Original photographer</b>")
        with patch.object(self.client, "api", side_effect=api):
            result = self.run_job(self.job())
        self.assertEqual(result.status, "completed")
        for photo in self.db.query(Photo).all():
            self.assertEqual(photo.source_author, "Original photographer")
            self.assertEqual(photo.uploaded_by, self.admin.id)
            self.assertEqual(photo_out(photo).uploader_name, "Original photographer")

    def test_import_preserves_explicit_people_without_face_detection(self):
        original_api = self.client.api
        def api(*args, **kwargs):
            return dict(original_api(*args, **kwargs), people=[{"name": "<b>Jane Doe</b>"}, "John", "Jane Doe", "jane doe"])
        with patch.object(self.client, "api", side_effect=api), patch("app.faces.enqueue_scan") as enqueue:
            result = self.run_job(self.job())
        self.assertEqual(result.status, "completed")
        enqueue.assert_not_called()
        self.assertEqual(self.db.query(FaceScan).count(), 0)
        self.assertEqual(photo_out(self.db.query(Photo).first()).people, ["Jane Doe", "John"])

    def test_retry_backfills_credit_without_downloading_or_replacing_local_edits(self):
        self.run_job(self.job())
        photo = self.db.query(Photo).first()
        photo.title = "Local title"
        self.db.commit()
        downloads = self.client.downloads
        original_api = self.client.api
        def api(*args, **kwargs):
            return dict(original_api(*args, **kwargs), author="Original photographer")
        with patch.object(self.client, "api", side_effect=api):
            result = self.run_job(self.job())
        self.assertEqual((result.imported, result.skipped), (0, 3))
        self.assertEqual(self.client.downloads, downloads)
        self.assertEqual(self.db.get(Photo, photo.id).title, "Local title")
        self.assertEqual(self.db.get(Photo, photo.id).source_author, "Original photographer")

    def test_missing_source_credit_falls_back_to_importing_user(self):
        self.run_job(self.job())
        photo = self.db.query(Photo).first()
        self.assertIsNone(photo.source_author)
        self.assertEqual(photo_out(photo).uploader_name, "Admin")

    def test_retry_keeps_completed_items_if_credit_metadata_is_unavailable(self):
        self.run_job(self.job())
        downloads = self.client.downloads
        with patch.object(self.client, "api", side_effect=PiwigoError("Access denied")):
            result = self.run_job(self.job())
        self.assertEqual(result.status, "completed")
        self.assertEqual((result.imported, result.skipped), (0, 3))
        self.assertEqual(self.client.downloads, downloads)

    def test_cancel_during_download_keeps_categories_but_no_partial_photo_files(self):
        job = self.job()
        def cancel():
            with self.sessions() as db:
                row = db.get(PiwigoImportJob, job.id)
                row.cancel_requested = True
                db.commit()
        self.client.before_download = cancel
        result = self.run_job(job)
        self.assertEqual(result.status, "cancelled")
        self.assertEqual(self.db.query(Photo).count(), 0)
        self.assertFalse(any(path.is_file() for path in self.settings.media_root.rglob("*")))

    def test_reassigned_administrator_cannot_continue_import(self):
        job = self.job()
        self.admin.role = "viewer"
        self.db.commit()
        result = self.run_job(job)
        self.assertEqual(result.status, "failed")
        self.assertEqual(self.db.query(Photo).count(), 0)

    def test_cancellation_after_conversion_cleans_generated_files(self):
        job = self.job()
        def convert(*args):
            stored = media.store_image(*args)
            with self.sessions() as db:
                row = db.get(PiwigoImportJob, job.id)
                row.cancel_requested = True
                db.commit()
            return stored
        with patch.object(importer, "store_image", side_effect=convert):
            result = self.run_job(job)
        self.assertEqual(result.status, "cancelled")
        self.assertFalse(any(path.is_file() for path in self.settings.media_root.rglob("*")))

    def test_one_bad_file_does_not_discard_successful_items(self):
        original = self.client.download
        def download(url, limit):
            if url.endswith("102.jpg"):
                raise PiwigoFileError("The Piwigo file could not be downloaded.")
            return original(url, limit)
        self.client.download = download
        result = self.run_job(self.job())
        self.assertEqual(result.status, "completed_with_errors")
        self.assertEqual((result.imported, result.failed), (2, 1))
        self.assertEqual(len(json.loads(result.errors)), 1)


if __name__ == "__main__":
    unittest.main()
