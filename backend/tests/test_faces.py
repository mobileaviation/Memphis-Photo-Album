import asyncio
import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi import HTTPException, UploadFile
from pydantic import ValidationError
from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app import faces, media
from app.database import Base
from app.models import Album, Category, User, Photo, PhotoFace, Person, FaceScan, PhotoPerson
from app.routers import faces as routes
from app.routers.photos import list_photos, upload_photos
from app.serializers import photo_out


class FaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.engine = create_engine(f"sqlite:///{root / 'test.sqlite'}")
        @event.listens_for(self.engine, "connect")
        def fk(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.sessions()
        self.album = Album(name="Family", slug="family")
        self.other = Album(name="Other", slug="other")
        self.db.add_all([self.album, self.other])
        self.db.flush()
        self.admin = User(username="admin", display_name="Admin", role="admin", is_active=True, password_hash="test")
        self.editor = User(username="editor", display_name="Editor", role="editor", album_id=self.album.id, is_active=True, password_hash="test")
        self.viewer = User(username="viewer", display_name="Viewer", role="viewer", album_id=self.album.id, is_active=True, password_hash="test")
        self.outsider = User(username="other", display_name="Other", role="editor", album_id=self.other.id, is_active=True, password_hash="test")
        self.category = Category(album_id=self.album.id, name="Trips")
        self.db.add_all([self.admin, self.editor, self.viewer, self.outsider, self.category])
        self.db.flush()
        self.child = Category(album_id=self.album.id, name="Beach", parent_id=self.category.id)
        self.db.add(self.child)
        self.db.flush()
        self.photo = self.add_photo(self.category.id)
        self.child_photo = self.add_photo(self.child.id)
        self.db.commit()
        settings = replace(media.settings, media_root=root)
        self.patches = [patch.object(faces, "SessionLocal", self.sessions), patch.object(media, "settings", settings)]
        for item in self.patches:
            item.start()
        Image.new("RGB", (200, 100), "white").save(root / "display.jpg")

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.db.close()
        self.engine.dispose()
        self.temp.cleanup()

    def add_photo(self, category_id=None, video=False):
        photo = Photo(album_id=self.album.id, category_id=category_id, storage_key="original.jpg", display_key="display.jpg",
                      thumb_key="thumb.jpg", original_name="example.jpg", mime_type="video/mp4" if video else "image/jpeg")
        self.db.add(photo)
        self.db.flush()
        return photo

    def add_face(self, person=None, photo=None, embedding=None):
        face = PhotoFace(photo_id=(photo or self.photo).id, x=0.1, y=0.1, width=0.3, height=0.5, person=person,
                         embedding=embedding,
                         embedding_version=faces.MODEL_VERSION if embedding else None)
        self.db.add(face)
        self.db.commit()
        return face

    def embedding(self, *values):
        vectors = np.zeros(faces.EMBEDDING_SIZE, dtype=np.float32)
        vectors[:len(values)] = values
        norm = np.linalg.norm(vectors)
        if norm:
            vectors /= norm
        return vectors.tobytes()

    def review(self, **changes):
        params = dict(album_id=self.album.id, category_id=None, photo_ids=[], person_id=None,
                      unassigned=False, uncategorized=False, page=1, user=self.editor, db=self.db)
        params.update(changes)
        return routes.list_faces(**params)

    def test_detection_is_background_only_and_idempotent(self):
        self.assertTrue(faces.enqueue_scan(self.db, self.photo))
        self.db.commit()
        self.assertFalse(faces.enqueue_scan(self.db, self.photo))
        self.assertEqual(self.db.query(PhotoFace).count(), 0)
        regions = [(0.1, 0.1, 0.3, 0.5, None), (0.6, 0.1, 0.2, 0.4, None)]
        with patch.object(faces, "detect_faces", return_value=regions):
            self.assertTrue(faces.process_next_scan())
            self.assertFalse(faces.process_next_scan())
        self.db.expire_all()
        detected = self.db.query(PhotoFace).order_by(PhotoFace.id).all()
        self.assertEqual(len(detected), 2)
        self.assertTrue(all(face.person_id is None for face in detected))
        routes.assign_face(detected[0].id, routes.AssignIn(name="Jane"), self.editor, self.db)
        routes.set_reference(detected[0].id, routes.ReferenceIn(enabled=True), self.admin, self.db)
        faces.enqueue_scan(self.db, self.photo)
        self.db.commit()
        with patch.object(faces, "detect_faces", return_value=regions):
            faces.process_next_scan()
        self.db.expire_all()
        self.assertEqual(self.db.query(PhotoFace).count(), 2)
        self.assertEqual(self.db.get(PhotoFace, detected[0].id).person.name, "Jane")
        self.assertTrue(self.db.get(PhotoFace, detected[0].id).is_reference)

    def test_failed_scan_can_retry_and_interrupted_work_recovers(self):
        faces.enqueue_scan(self.db, self.photo)
        self.db.commit()
        with patch.object(faces, "detect_faces", side_effect=OSError("private/path/secret")):
            faces.process_next_scan()
        self.db.expire_all()
        scan = self.db.get(FaceScan, self.photo.id)
        self.assertEqual(scan.status, "failed")
        self.assertNotIn("secret", scan.error)
        self.assertTrue(faces.enqueue_scan(self.db, self.photo))
        scan.status = "running"
        self.db.commit()
        faces.initialize_face_scans()
        self.db.expire_all()
        self.assertEqual(self.db.get(FaceScan, self.photo.id).status, "queued")

    def test_videos_are_not_scanned(self):
        video = self.add_photo(video=True)
        self.assertFalse(faces.enqueue_scan(self.db, video))
        self.assertIsNone(self.db.get(FaceScan, video.id))

    def test_upload_enqueues_detection_without_doing_it_in_request(self):
        image = io.BytesIO()
        Image.new("RGB", (100, 100), "white").save(image, "JPEG")
        image.seek(0)
        upload = UploadFile(filename="upload.jpg", file=image)
        with patch.object(faces, "detect_regions") as detect:
            result = asyncio.run(upload_photos(files=[upload], album_id=self.album.id,
                category_id=self.category.id, user=self.editor, db=self.db, combine_live_photos=True))
        self.assertEqual(result.uploaded, 1)
        detect.assert_not_called()
        self.assertEqual(self.db.get(FaceScan, result.photos[0].id).status, "queued")
        self.assertEqual(result.photos[0].people, [])

    def test_manual_assignment_adds_searchable_metadata_and_renames_propagate(self):
        face = self.add_face()
        result = routes.assign_face(face.id, routes.AssignIn(name="  Jane   Doe "), self.editor, self.db)
        self.assertEqual(result["name"], "Jane Doe")
        self.db.expire_all()
        self.assertEqual(photo_out(self.db.get(Photo, self.photo.id)).people, ["Jane Doe"])
        second = self.add_face()
        routes.assign_face(second.id, routes.AssignIn(name="jane doe"), self.editor, self.db)
        self.assertEqual(self.db.query(Person).count(), 1)
        person_id = result["person_id"]
        routes.rename_person(person_id, routes.PersonName(name="Jane Smith"), self.admin, self.db)
        self.db.expire_all()
        page = list_photos(album_id=self.album.id, category_id=None, include_descendants=True, uncategorized=False,
                           q="Jane Smith", min_rating=0, sort="newest", page=1, page_size=48, user=self.viewer, db=self.db)
        self.assertEqual(page.total, 1)
        self.assertEqual(page.items[0].people, ["Jane Smith"])

    def test_cross_album_assignment_and_review_are_rejected(self):
        face = self.add_face()
        foreign = faces.find_or_create_person(self.db, self.other.id, "Other")
        self.db.commit()
        with self.assertRaises(HTTPException):
            routes.assign_face(face.id, routes.AssignIn(person_id=foreign.id), self.editor, self.db)
        with self.assertRaises(HTTPException):
            self.review(user=self.outsider)
        with self.assertRaises(HTTPException):
            routes.face_crop(face.id, self.outsider, self.db)
        with self.assertRaises(HTTPException):
            routes.assign_face(face.id, routes.AssignIn(name="Jane"), self.viewer, self.db)

    def test_reference_limit_five_enforced_and_reassignment_clears_reference(self):
        person = faces.find_or_create_person(self.db, self.album.id, "Jane")
        self.db.commit()
        detected = [self.add_face(person) for _ in range(6)]
        for face in detected[:5]:
            routes.set_reference(face.id, routes.ReferenceIn(enabled=True), self.admin, self.db)
        # Idempotent reference updates are allowed at the limit.
        routes.set_reference(detected[0].id, routes.ReferenceIn(enabled=True), self.admin, self.db)
        with self.assertRaises(HTTPException) as error:
            routes.set_reference(detected[5].id, routes.ReferenceIn(enabled=True), self.admin, self.db)
        self.assertEqual(error.exception.status_code, 409)
        routes.set_reference(detected[0].id, routes.ReferenceIn(enabled=False), self.admin, self.db)
        routes.set_reference(detected[5].id, routes.ReferenceIn(enabled=True), self.admin, self.db)
        routes.assign_face(detected[5].id, routes.AssignIn(name="John"), self.editor, self.db)
        self.assertFalse(self.db.get(PhotoFace, detected[5].id).is_reference)

    def test_dismissal_removes_name_and_reference_from_metadata(self):
        face = self.add_face()
        routes.assign_face(face.id, routes.AssignIn(name="Jane"), self.editor, self.db)
        routes.set_reference(face.id, routes.ReferenceIn(enabled=True), self.admin, self.db)
        routes.assign_face(face.id, routes.AssignIn(dismissed=True), self.editor, self.db)
        self.db.expire_all()
        self.assertEqual(self.review()["total"], 0)
        self.assertEqual(photo_out(self.db.get(Photo, self.photo.id)).people, [])
        self.assertFalse(self.db.get(PhotoFace, face.id).is_reference)

    def test_crop_is_authenticated_and_validated(self):
        face = self.add_face()
        response = routes.face_crop(face.id, self.viewer, self.db)
        async def body():
            return b"".join([part async for part in response.body_iterator])
        with Image.open(io.BytesIO(asyncio.run(body()))) as image:
            self.assertEqual(image.size, (60, 50))
        for box in ({"x": -0.1, "y": 0, "width": 0.1, "height": 0.1},
                    {"x": 0.9, "y": 0, "width": 0.2, "height": 0.1}):
            with self.assertRaises(ValidationError):
                routes.BoxIn(**box)
        routes.edit_box(face.id, routes.BoxIn(x=0, y=0, width=1, height=1), self.admin, self.db)
        self.assertEqual(self.db.get(PhotoFace, face.id).width, 1)

    def test_manual_category_scan_includes_descendants_and_deduplicates_jobs(self):
        with patch.object(routes, "detector_available", return_value=True):
            result = routes.start_scan(routes.ScanIn(album_id=self.album.id, category_id=self.category.id), self.editor, self.db)
            self.assertEqual(result["queued"], 2)
            self.assertEqual(routes.start_scan(routes.ScanIn(album_id=self.album.id), self.editor, self.db)["queued"], 0)
        self.assertEqual(self.db.query(PhotoFace).count(), 0)
        self.assertEqual(self.review(category_id=self.category.id)["scans"], {"queued": 2})

    def test_unavailable_detector_returns_clear_error(self):
        with patch.object(routes, "detector_available", return_value=False), self.assertRaises(HTTPException) as error:
            routes.start_scan(routes.ScanIn(album_id=self.album.id), self.editor, self.db)
        self.assertEqual(error.exception.status_code, 503)

    def test_person_deletion_preserves_photos_and_clears_labels(self):
        face = self.add_face()
        person_id = routes.assign_face(face.id, routes.AssignIn(name="Jane"), self.editor, self.db)["person_id"]
        faces.import_people_labels(self.db, self.photo, ["Jane"])
        self.db.commit()
        routes.delete_person(person_id, self.admin, self.db)
        self.db.expire_all()
        self.assertEqual(self.db.query(Photo).count(), 2)
        self.assertEqual(self.db.query(PhotoPerson).count(), 0)
        self.assertIsNone(self.db.get(PhotoFace, face.id).person_id)
        self.assertTrue(self.db.get(PhotoFace, face.id).label_locked)

    def test_deleting_photo_cascades_regions_and_scan(self):
        self.add_face()
        faces.enqueue_scan(self.db, self.photo)
        self.db.commit()
        self.db.delete(self.photo)
        self.db.commit()
        self.assertEqual(self.db.query(PhotoFace).count(), 0)
        self.assertEqual(self.db.query(FaceScan).count(), 0)

    def test_reference_crop_and_people_mutations_are_admin_only(self):
        for path in ("/faces/{face_id}/reference", "/faces/{face_id}/box", "/face-people/{person_id}"):
            for route in routes.router.routes:
                if route.path == path:
                    self.assertTrue(any(item.call is routes.require_admin for item in route.dependant.dependencies))

    def test_scan_stores_embeddings_without_naming_or_duplicating(self):
        faces.enqueue_scan(self.db, self.photo)
        self.db.commit()
        embedding = self.embedding(1)
        regions = [(0.1, 0.1, 0.3, 0.5, embedding), (0.6, 0.1, 0.2, 0.4, None)]
        with patch.object(faces, "detect_faces", return_value=regions):
            faces.process_next_scan()
        self.db.expire_all()
        detected = self.db.query(PhotoFace).order_by(PhotoFace.id).all()
        self.assertEqual(len(detected), 2)
        self.assertEqual(detected[0].embedding, embedding)
        self.assertEqual(detected[0].embedding_version, faces.MODEL_VERSION)
        self.assertIsNone(detected[0].person_id, "No named gallery exists yet, so no automatic label")
        self.assertIsNone(detected[1].embedding)
        faces.enqueue_scan(self.db, self.photo)
        self.db.commit()
        with patch.object(faces, "detect_faces", return_value=regions):
            faces.process_next_scan()
        self.db.expire_all()
        self.assertEqual(self.db.query(PhotoFace).count(), 2)
        self.assertEqual(self.db.query(PhotoFace).first().embedding, embedding)

    def test_scan_auto_confirms_strong_unambiguous_match(self):
        jane = faces.find_or_create_person(self.db, self.album.id, "Jane")
        self.add_face(jane, embedding=self.embedding(1))
        photo = self.add_photo()
        faces.enqueue_scan(self.db, photo)
        self.db.commit()
        regions = [(0.1, 0.1, 0.3, 0.5, self.embedding(1, 0.02))]
        with patch.object(faces, "detect_faces", return_value=regions):
            faces.process_next_scan()
        self.db.expire_all()
        detected = self.db.query(PhotoFace).filter_by(photo_id=photo.id).one()
        self.assertEqual(detected.person_id, jane.id)
        self.assertTrue(detected.label_locked)
        self.assertFalse(detected.is_reference)

    def test_scan_keeps_weak_and_ambiguous_matches_for_review(self):
        jane = faces.find_or_create_person(self.db, self.album.id, "Jane")
        self.add_face(jane, embedding=self.embedding(1))
        weak_photo = self.add_photo()
        faces.enqueue_scan(self.db, weak_photo)
        self.db.commit()
        with patch.object(faces, "detect_faces",
                          return_value=[(0.1, 0.1, 0.3, 0.5, self.embedding(1, 1.5))]):
            faces.process_next_scan()
        self.db.expire_all()
        weak = self.db.query(PhotoFace).filter_by(photo_id=weak_photo.id).one()
        self.assertIsNone(weak.person_id)
        item = next(row for row in self.review()["items"] if row["id"] == weak.id)
        self.assertEqual(item["suggestions"][0]["person_id"], jane.id)

        john = faces.find_or_create_person(self.db, self.album.id, "John")
        self.add_face(john, embedding=self.embedding(1, 0.02))
        ambiguous_photo = self.add_photo()
        faces.enqueue_scan(self.db, ambiguous_photo)
        self.db.commit()
        with patch.object(faces, "detect_faces",
                          return_value=[(0.1, 0.1, 0.3, 0.5, self.embedding(1))]):
            faces.process_next_scan()
        self.db.expire_all()
        ambiguous = self.db.query(PhotoFace).filter_by(photo_id=ambiguous_photo.id).one()
        self.assertIsNone(ambiguous.person_id)
        item = next(row for row in self.review()["items"] if row["id"] == ambiguous.id)
        self.assertEqual(item["suggestions"], [])

    def test_startup_sweep_auto_confirms_existing_strong_matches(self):
        jane = faces.find_or_create_person(self.db, self.album.id, "Jane")
        self.add_face(jane, embedding=self.embedding(1))
        unnamed = self.add_face(photo=self.child_photo, embedding=self.embedding(1, 0.02))
        self.assertEqual(faces.auto_confirm_existing_faces(), 1)
        self.db.expire_all()
        self.assertEqual(self.db.get(PhotoFace, unnamed.id).person_id, jane.id)

    def test_manual_clear_locks_an_auto_label_against_reconfirmation(self):
        jane = faces.find_or_create_person(self.db, self.album.id, "Jane")
        self.add_face(jane, embedding=self.embedding(1))
        target = self.add_face(photo=self.child_photo, embedding=self.embedding(1, 0.02))
        self.assertEqual(faces.auto_confirm_faces(self.db, self.album.id), 1)
        self.db.commit()
        routes.assign_face(target.id, routes.AssignIn(), self.editor, self.db)
        self.db.expire_all()
        self.assertIsNone(self.db.get(PhotoFace, target.id).person_id)
        self.assertEqual(faces.auto_confirm_faces(self.db, self.album.id), 0)
        self.db.commit()
        self.db.expire_all()
        self.assertIsNone(self.db.get(PhotoFace, target.id).person_id)

    def test_manual_assignment_auto_confirms_matching_faces_in_album(self):
        target = self.add_face(embedding=self.embedding(1))
        match = self.add_face(photo=self.child_photo, embedding=self.embedding(1, 0.02))
        weak = self.add_face(photo=self.child_photo, embedding=self.embedding(1, 1.5))
        routes.assign_face(target.id, routes.AssignIn(name="Jane"), self.editor, self.db)
        self.db.expire_all()
        target = self.db.get(PhotoFace, target.id)
        match = self.db.get(PhotoFace, match.id)
        weak = self.db.get(PhotoFace, weak.id)
        self.assertEqual(match.person_id, target.person_id)
        self.assertIsNone(weak.person_id)
        item = next(row for row in self.review()["items"] if row["id"] == weak.id)
        self.assertEqual(item["suggestions"][0]["person_id"], target.person_id)

    def test_auto_confirmation_does_not_cross_albums(self):
        other_person = faces.find_or_create_person(self.db, self.other.id, "Other")
        other_photo = Photo(album_id=self.other.id, storage_key="original.jpg", display_key="display.jpg",
                            thumb_key="thumb.jpg", original_name="other.jpg", mime_type="image/jpeg")
        self.db.add(other_photo)
        self.db.flush()
        self.add_face(other_person, photo=other_photo, embedding=self.embedding(1))
        unnamed = self.add_face(photo=self.child_photo, embedding=self.embedding(1))
        self.assertEqual(faces.auto_confirm_faces(self.db, self.album.id), 0)
        self.db.commit()
        self.db.expire_all()
        self.assertIsNone(self.db.get(PhotoFace, unnamed.id).person_id)

    def test_suggestions_use_named_faces_and_confirmation(self):
        jane = faces.find_or_create_person(self.db, self.album.id, "Jane")
        self.add_face(jane, embedding=self.embedding(1))
        # Below the 70% auto-confirm threshold but above the suggestion threshold.
        unnamed = self.add_face(photo=self.child_photo, embedding=self.embedding(1, 1.5))
        item = next(row for row in self.review()["items"] if row["id"] == unnamed.id)
        self.assertIsNone(item["person_id"], "A suggestion is not a label")
        self.assertEqual(item["suggestions"][0]["person_id"], jane.id)
        self.assertEqual(item["suggestions"][0]["name"], "Jane")
        self.assertGreater(item["suggestions"][0]["score"], 0.5)
        routes.assign_face(unnamed.id, routes.AssignIn(person_id=jane.id), self.editor, self.db)
        self.db.expire_all()
        confirmed = next(row for row in self.review()["items"] if row["id"] == unnamed.id)
        self.assertEqual(confirmed["person_id"], jane.id)
        self.assertEqual(confirmed["suggestions"], [])

    def test_weak_and_ambiguous_suggestions_are_suppressed(self):
        jane = faces.find_or_create_person(self.db, self.album.id, "Jane")
        john = faces.find_or_create_person(self.db, self.album.id, "John")
        self.add_face(jane, embedding=self.embedding(1))
        different = self.add_face(photo=self.child_photo, embedding=self.embedding(0, 1))
        item = next(row for row in self.review()["items"] if row["id"] == different.id)
        self.assertEqual(item["suggestions"], [], "Similarity below the threshold is not suggested")
        self.db.delete(different)
        self.db.commit()
        # Two named people score almost equally: do not guess between them.
        self.add_face(john, embedding=self.embedding(1, 0.02))
        ambiguous = self.add_face(photo=self.child_photo, embedding=self.embedding(1))
        item = next(row for row in self.review()["items"] if row["id"] == ambiguous.id)
        self.assertEqual(item["suggestions"], [])

    def test_suggestions_do_not_cross_albums(self):
        other_person = faces.find_or_create_person(self.db, self.other.id, "Other")
        other_photo = Photo(album_id=self.other.id, storage_key="original.jpg", display_key="display.jpg",
                            thumb_key="thumb.jpg", original_name="other.jpg", mime_type="image/jpeg")
        self.db.add(other_photo)
        self.db.flush()
        self.add_face(other_person, photo=other_photo, embedding=self.embedding(1))
        unnamed = self.add_face(photo=self.child_photo, embedding=self.embedding(1))
        item = next(row for row in self.review()["items"] if row["id"] == unnamed.id)
        self.assertEqual(item["suggestions"], [])

    def test_startup_requeues_legacy_regions_for_embeddings(self):
        face = self.add_face()
        self.db.add(FaceScan(photo_id=face.photo_id, status="done"))
        self.db.commit()
        with patch.object(faces, "recognition_available", return_value=True):
            faces.initialize_face_scans()
        self.db.expire_all()
        self.assertEqual(self.db.get(FaceScan, self.photo.id).status, "queued")

    def test_model_downloader_is_stdlib_only_and_lfs_aware(self):
        script = Path(__file__).resolve().parent.parent / "scripts" / "download_face_models.py"
        result = subprocess.run([sys.executable, "-S", str(script), "--help"],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        spec = importlib.util.spec_from_file_location("download_face_models", script)
        downloader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(downloader)
        # raw.githubusercontent.com serves a Git LFS pointer for these models.
        self.assertIn("/opencv_zoo/raw/", downloader.DEFAULT_BASE_URL)
        pointer = Path(self.temp.name) / "lfs-pointer"
        pointer.write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\n")
        self.assertTrue(downloader.is_lfs_pointer(pointer))
        self.assertFalse(downloader.is_lfs_pointer(Path(self.temp.name) / "display.jpg"))

    def test_real_detector_loads_and_blank_image_has_no_faces(self):
        self.assertTrue(faces.detector_available())
        self.assertEqual(faces.detect_regions(Path(self.temp.name) / "display.jpg"), [])


if __name__ == "__main__":
    unittest.main()
