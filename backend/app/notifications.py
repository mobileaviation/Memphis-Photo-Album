"""Album-scoped inbox records and a durable, best-effort Web Push outbox."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
from pathlib import Path

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException, webpush
from sqlalchemy import or_

from .config import BACKEND_DIR
from .database import SessionLocal
from .models import Album, Notification, PushSubscription, User

log = logging.getLogger("photoalbum.notifications")
_private_key = None
_public_key = None


def initialize_push() -> None:
    global _private_key, _public_key
    path = Path(os.getenv("VAPID_PRIVATE_KEY_FILE", str(BACKEND_DIR / ".vapid-private.pem")))
    if not path.is_absolute():
        path = BACKEND_DIR / path
    try:
        if not path.exists():
            key = ec.generate_private_key(ec.SECP256R1())
            with path.open("xb") as output:
                output.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            path.chmod(0o600)
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
            raise ValueError("Web Push requires a P-256 private key")
        public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        _public_key = base64.urlsafe_b64encode(public).rstrip(b"=").decode("ascii")
        _private_key = str(path)
    except Exception:
        log.exception("Push setup failed; in-app notifications remain available")


def public_key() -> str | None:
    return _public_key


def notify_upload(db, album_id: int, category_id: int | None, uploader: User, count: int, first_photo_id: int | None = None, video_count: int = 0) -> None:
    """Called in the same transaction as successful uploads: one alert per batch/user."""
    if count < 1:
        return
    album = db.get(Album, album_id)
    recipients = db.query(User).filter(User.is_active.is_(True), or_(User.role == "admin", User.album_id == album_id)).all()
    singular, plural = ("video", "videos") if video_count == count else ("item", "items") if video_count else ("photo", "photos")
    noun = singular if count == 1 else plural
    for recipient in recipients:
        db.add(Notification(
            user_id=recipient.id, album_id=album_id, category_id=category_id,
            first_photo_id=first_photo_id,
            title=f"{count} new {noun}"[:200],
            body=f"{uploader.display_name} added {count} {noun} to {album.name}."[:500],
        ))


def notification_url(notification: Notification) -> str:
    query = f"notification={notification.id}"
    if notification.category_id is not None:
        query += f"&category={notification.category_id}"
    if notification.first_photo_id is not None:
        query += f"&photo={notification.first_photo_id}"
    return f"/album/{notification.album_id}?{query}"


def push_payload(notification: Notification, locale: str = "en") -> str:
    title, body = notification.title, notification.body
    if locale == "nl":
        match = re.fullmatch(r"(\d+) new (photos?|videos?|items?)", title)
        if match:
            noun = {"photo": "foto", "photos": "foto’s", "video": "video", "videos": "video’s", "item": "item", "items": "items"}[match[2]]
            title = f"{match[1]} nieuwe {noun}"
        match = re.fullmatch(r"(.+) added (\d+) (photos?|videos?|items?) to (.+)\.", body)
        if match:
            noun = {"photo": "foto", "photos": "foto’s", "video": "video", "videos": "video’s", "item": "item", "items": "items"}[match[3]]
            body = f"{match[1]} heeft {match[2]} {noun} toegevoegd aan {match[4]}."
    return json.dumps({"title": title, "body": body, "tag": f"photoalbum-{notification.id}", "url": notification_url(notification)})


class NoRedirectSession(requests.Session):
    def request(self, *args, **kwargs):
        kwargs["allow_redirects"] = False
        return super().request(*args, **kwargs)


def dispatch_pending() -> None:
    if not _private_key:
        return
    with SessionLocal() as db, NoRedirectSession() as http:
        notifications = db.query(Notification).filter(Notification.push_processed.is_(False)).order_by(Notification.id).limit(100).all()
        for notification in notifications:
            user = db.get(User, notification.user_id)
            # Re-check permissions at delivery, not only when the upload occurred.
            if not user or not user.is_active or (user.role != "admin" and user.album_id != notification.album_id):
                notification.push_processed = True
                db.commit()
                continue
            subscriptions = db.query(PushSubscription).filter(PushSubscription.user_id == user.id).all()
            retry = False
            for subscription in subscriptions:
                try:
                    webpush(
                        subscription_info={"endpoint": subscription.endpoint, "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth}},
                        data=push_payload(notification, subscription.locale), vapid_private_key=_private_key,
                        vapid_claims={"sub": os.getenv("VAPID_SUBJECT", "mailto:admin@photoalbum.local")},
                        ttl=3600, timeout=10, requests_session=http,
                    )
                except WebPushException as error:
                    status = error.response.status_code if error.response is not None else None
                    if status in (404, 410):
                        db.delete(subscription)
                    else:
                        retry = True
                        log.warning("Push delivery failed for subscription %s (status %s)", subscription.id, status)
                except Exception:
                    retry = True
                    log.warning("Push transport failed for subscription %s", subscription.id)
            notification.push_attempts += 1
            notification.push_processed = not retry or notification.push_attempts >= 3
            db.commit()


async def run_push_worker() -> None:
    while True:
        try:
            await asyncio.to_thread(dispatch_pending)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Push outbox processing failed; will retry")
        await asyncio.sleep(15)
