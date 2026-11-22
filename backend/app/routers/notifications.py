from __future__ import annotations

import base64
import hashlib
from datetime import datetime, timezone
from urllib.parse import urlparse
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
from cryptography.hazmat.primitives.asymmetric import ec

from ..database import get_db
from ..deps import get_current_user
from ..models import Notification, PushSubscription, User
from ..notifications import notification_url, public_key

router = APIRouter(prefix="/notifications", tags=["notifications"])


def visible_notifications(db: Session, user: User):
    query = db.query(Notification).filter(Notification.user_id == user.id)
    if user.role != "admin":
        query = query.filter(Notification.album_id == user.album_id)
    return query


@router.get("")
def inbox(page: int = Query(default=1, ge=1), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = visible_notifications(db, user)
    total = query.count()
    unread = query.filter(Notification.read_at.is_(None)).count()
    rows = query.order_by(Notification.id.desc()).offset((page - 1) * 30).limit(30).all()
    return {"unread_count": unread, "total": total, "items": [{
        "id": item.id, "title": item.title, "body": item.body,
        "created_at": item.created_at, "read": item.read_at is not None,
        "url": notification_url(item),
    } for item in rows]}


@router.post("/read-all")
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    visible_notifications(db, user).filter(Notification.read_at.is_(None)).update({Notification.read_at: datetime.now(timezone.utc).replace(tzinfo=None)}, synchronize_session=False)
    db.commit()
    return {"detail": "Notifications marked as read."}


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = visible_notifications(db, user).filter(Notification.id == notification_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Notification not found.")
    item.read_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return {"detail": "Notification marked as read."}


class PushEndpoint(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2048)

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, value):
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower()
        # Never let user-supplied endpoints turn the push sender into an SSRF proxy.
        allowed = host == "fcm.googleapis.com" or any(
            host.endswith(suffix) for suffix in (".push.services.mozilla.com", ".push.apple.com", ".notify.windows.com")
        )
        if parsed.scheme != "https" or not allowed or parsed.username or parsed.password or parsed.port not in (None, 443) or parsed.fragment:
            raise ValueError("Unsupported push service endpoint.")
        return value


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=80, max_length=128)
    auth: str = Field(min_length=20, max_length=64)

    @field_validator("p256dh", "auth")
    @classmethod
    def validate_key(cls, value, info):
        try:
            decoded = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        except Exception:
            raise ValueError("Invalid push encryption key.")
        if (info.field_name == "p256dh" and (len(decoded) != 65 or decoded[0] != 4)) or (info.field_name == "auth" and len(decoded) != 16):
            raise ValueError("Invalid push encryption key.")
        if info.field_name == "p256dh":
            ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), decoded)
        return value


class PushIn(PushEndpoint):
    keys: PushKeys
    locale: Literal["nl", "en"] = "en"


@router.get("/push/key")
def push_key(user: User = Depends(get_current_user)):
    return {"public_key": public_key(), "enabled": public_key() is not None}


@router.post("/push/subscribe")
def subscribe(payload: PushIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not public_key():
        raise HTTPException(status_code=503, detail="Push notifications are not configured.")
    digest = hashlib.sha256(payload.endpoint.encode()).hexdigest()
    subscription = db.query(PushSubscription).filter(PushSubscription.endpoint_hash == digest).first()
    if subscription is None:
        if db.query(PushSubscription).filter(PushSubscription.user_id == user.id).count() >= 10:
            raise HTTPException(status_code=400, detail="Too many registered devices. Disable notifications on an old device first.")
        subscription = PushSubscription(endpoint_hash=digest, endpoint=payload.endpoint)
        db.add(subscription)
    subscription.user_id = user.id
    subscription.p256dh = payload.keys.p256dh
    subscription.auth = payload.keys.auth
    subscription.locale = payload.locale
    db.commit()
    return {"detail": "Phone notifications enabled on this device."}


@router.delete("/push/subscribe")
def unsubscribe(payload: PushEndpoint, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    digest = hashlib.sha256(payload.endpoint.encode()).hexdigest()
    db.query(PushSubscription).filter(PushSubscription.endpoint_hash == digest, PushSubscription.user_id == user.id).delete(synchronize_session=False)
    db.commit()
    return {"detail": "Phone notifications disabled on this device."}
