import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from pydantic import ValidationError
from pywebpush import WebPushException, webpush
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Album, Notification, Photo, PushSubscription, User
from app import notifications
from app.routers.notifications import PushEndpoint, PushKeys, PushIn, mark_read, visible_notifications


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.sessions()
        self.album = Album(name="First album", slug="first")
        self.other_album = Album(name="Other album", slug="other")
        self.db.add_all([self.album, self.other_album])
        self.db.flush()
        self.admin = self.user("admin", "admin")
        self.editor = self.user("editor", "editor", self.album.id)
        self.viewer = self.user("viewer", "viewer", self.album.id)
        self.other_viewer = self.user("other", "viewer", self.other_album.id)
        self.disabled = self.user("disabled", "viewer", self.album.id, False)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def user(self, name, role, album_id=None, active=True):
        user = User(username=name, display_name=name, role=role, album_id=album_id, is_active=active, password_hash="test")
        self.db.add(user)
        self.db.flush()
        return user

    def notify(self, count=3):
        notifications.notify_upload(self.db, self.album.id, None, self.editor, count)
        self.db.commit()

    def subscription(self):
        self.db.add(PushSubscription(user_id=self.viewer.id, endpoint_hash="a" * 64, endpoint="https://fcm.googleapis.com/test", p256dh="test", auth="test"))
        self.db.commit()

    def dispatch(self, sender):
        with patch.object(notifications, "SessionLocal", self.sessions), patch.object(notifications, "_private_key", "test-key"), patch.object(notifications, "webpush", sender):
            notifications.dispatch_pending()
        self.db.expire_all()

    def test_batch_notifies_only_active_album_users_and_admins_including_uploader(self):
        self.notify()
        rows = self.db.query(Notification).all()
        self.assertEqual({row.user_id for row in rows}, {self.admin.id, self.editor.id, self.viewer.id})
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row.title == "3 new photos" for row in rows))

    def test_failed_or_empty_upload_has_no_notifications(self):
        self.notify(0)
        self.assertEqual(self.db.query(Notification).count(), 0)

    def test_notification_transaction_rolls_back_with_upload(self):
        notifications.notify_upload(self.db, self.album.id, None, self.editor, 1)
        self.db.rollback()
        self.assertEqual(self.db.query(Notification).count(), 0)

    def test_inbox_and_mark_read_are_user_scoped(self):
        self.notify()
        row = visible_notifications(self.db, self.viewer).one()
        with self.assertRaises(HTTPException) as error:
            mark_read(row.id, self.editor, self.db)
        self.assertEqual(error.exception.status_code, 404)
        mark_read(row.id, self.viewer, self.db)
        self.assertIsNotNone(self.db.get(Notification, row.id).read_at)

    def test_permissions_are_rechecked_for_inbox_and_push_after_reassignment(self):
        self.notify()
        self.subscription()
        self.viewer.album_id = self.other_album.id
        self.db.commit()
        self.assertEqual(visible_notifications(self.db, self.viewer).count(), 0)
        sender = Mock()
        self.dispatch(sender)
        sender.assert_not_called()

    def test_expired_push_subscription_is_removed(self):
        self.notify()
        self.subscription()
        response = requests.Response()
        response.status_code = 410
        self.dispatch(Mock(side_effect=WebPushException("Gone", response=response)))
        self.assertEqual(self.db.query(PushSubscription).count(), 0)
        self.assertTrue(all(row.push_processed for row in self.db.query(Notification)))

    def test_transient_push_failure_retries_at_most_three_times(self):
        self.notify()
        self.subscription()
        response = requests.Response()
        response.status_code = 503
        sender = Mock(side_effect=WebPushException("Unavailable", response=response))
        for _ in range(4):
            self.dispatch(sender)
        self.assertEqual(sender.call_count, 3)
        self.assertTrue(self.db.query(Notification).filter_by(user_id=self.viewer.id).one().push_processed)

    def test_push_payload_has_safe_album_link_and_no_tokens(self):
        self.notify()
        self.subscription()
        sender = Mock()
        self.dispatch(sender)
        payload = json.loads(sender.call_args.kwargs["data"])
        self.assertTrue(payload["url"].startswith(f"/album/{self.album.id}?notification="))
        self.assertNotIn("token", payload["url"])

    def test_batch_notification_links_to_first_uploaded_photo(self):
        photo = Photo(album_id=self.album.id, storage_key="original.jpg", display_key="display.jpg", thumb_key="thumb.jpg", original_name="first.jpg")
        self.db.add(photo)
        self.db.flush()
        notifications.notify_upload(self.db, self.album.id, None, self.editor, 3, first_photo_id=photo.id)
        self.db.commit()
        for row in self.db.query(Notification):
            self.assertEqual(row.first_photo_id, photo.id)
            self.assertIn(f"&photo={photo.id}", notifications.notification_url(row))

    def test_missing_photo_reference_falls_back_to_album(self):
        self.notify()
        row = self.db.query(Notification).first()
        self.assertNotIn("photo=", notifications.notification_url(row))
        self.assertTrue(notifications.notification_url(row).startswith(f"/album/{self.album.id}?"))

    def test_push_uses_device_language_and_keeps_album_names(self):
        self.notify(2)
        row = self.db.query(Notification).first()
        dutch = json.loads(notifications.push_payload(row, "nl"))
        english = json.loads(notifications.push_payload(row, "en"))
        self.assertEqual(dutch["title"], "2 nieuwe foto’s")
        self.assertEqual(dutch["body"], "editor heeft 2 foto’s toegevoegd aan First album.")
        self.assertEqual(english["title"], "2 new photos")
        self.assertEqual(dutch["url"], english["url"])

    def test_video_upload_notifications_and_dutch_push_text(self):
        notifications.notify_upload(self.db, self.album.id, None, self.editor, 2, video_count=2)
        self.db.commit()
        row = self.db.query(Notification).first()
        self.assertEqual(row.title, "2 new videos")
        dutch = json.loads(notifications.push_payload(row, "nl"))
        self.assertEqual(dutch["title"], "2 nieuwe video’s")
        self.assertEqual(dutch["body"], "editor heeft 2 video’s toegevoegd aan First album.")

    def test_only_trusted_https_push_services_are_accepted(self):
        for endpoint in ("http://fcm.googleapis.com/test", "https://127.0.0.1/test", "https://example.com/test", "https://fcm.googleapis.com.evil.test/test", "https://fcm.googleapis.com:8443/test"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValidationError):
                PushEndpoint(endpoint=endpoint)
        for endpoint in ("https://fcm.googleapis.com/test", "https://web.push.apple.com/test", "https://updates.push.services.mozilla.com/test"):
            self.assertEqual(PushEndpoint(endpoint=endpoint).endpoint, endpoint)

    def test_real_push_encryption_and_signing_without_network(self):
        key = ec.generate_private_key(ec.SECP256R1())
        client_public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        encode = lambda value: base64.urlsafe_b64encode(value).rstrip(b"=").decode()
        keys = PushKeys(p256dh=encode(client_public), auth=encode(bytes(range(16))))
        payload = {"endpoint": "https://fcm.googleapis.com/test", "keys": keys.model_dump()}
        self.assertEqual(PushIn(**payload).locale, "en")
        self.assertEqual(PushIn(**payload, locale="nl").locale, "nl")
        with self.assertRaises(ValidationError):
            PushIn(**payload, locale="invalid")
        with tempfile.TemporaryDirectory() as directory:
            private = Path(directory) / "vapid.pem"
            private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            session = Mock()
            session.post.return_value.status_code = 201
            webpush(subscription_info={"endpoint": "https://fcm.googleapis.com/test", "keys": keys.model_dump()}, data='{"title":"Test"}',
                    vapid_private_key=str(private), vapid_claims={"sub": "mailto:admin@photoalbum.local"}, timeout=5, requests_session=session)
            session.post.assert_called_once()
            self.assertIn("authorization", {key.lower() for key in session.post.call_args.kwargs["headers"]})
            self.assertIsInstance(session.post.call_args.kwargs["data"], bytes)


if __name__ == "__main__":
    unittest.main()
