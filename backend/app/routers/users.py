from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_admin
from ..mail import (
    MailDeliveryError,
    MailNotConfigured,
    send_activation_email,
    send_test_email,
)
from ..models import Album, Category, Photo, User
from ..schemas import (
    MessageOut,
    TestMailIn,
    TestMailOut,
    UserCreate,
    UserInviteOut,
    UserOut,
    UserUpdate,
)
from ..security import create_activation_token, hash_activation_token, hash_password
from ..serializers import user_out

router = APIRouter(prefix="/users", tags=["users"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(email: str | None) -> str | None:
    if email is None:
        return None
    email = email.strip()
    if not email:
        return None
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Please enter a valid e-mail address.")
    return email


def _active_admin_count(db: Session, exclude_id: int | None = None) -> int:
    query = db.query(func.count(User.id)).filter(User.role == "admin", User.is_active.is_(True))
    if exclude_id is not None:
        query = query.filter(User.id != exclude_id)
    return int(query.scalar() or 0)


def _check_album(db: Session, album_id: int | None) -> int | None:
    if album_id is None:
        return None
    if not db.get(Album, album_id):
        raise HTTPException(status_code=400, detail="The selected album does not exist.")
    return album_id


def _activation_expiry() -> datetime:
    return datetime.utcnow() + timedelta(days=5)


def _send_invitation(user: User, token: str) -> tuple[bool, str]:
    try:
        send_activation_email(user, token)
        return True, "Invitation e-mail sent."
    except MailNotConfigured as exc:
        return False, str(exc)
    except MailDeliveryError as exc:
        return False, str(exc)


@router.post("/test-email", response_model=TestMailOut)
def test_mail(
    payload: TestMailIn,
    _: User = Depends(require_admin),
) -> TestMailOut:
    email = _validate_email(payload.email)
    if not email:
        raise HTTPException(status_code=400, detail="Please enter a valid e-mail address.")
    try:
        send_test_email(
            email,
            include_links=payload.include_links,
            plain_text=payload.plain_text,
            custom_text=payload.custom_text,
        )
    except (MailNotConfigured, MailDeliveryError) as exc:
        return TestMailOut(mail_sent=False, detail=str(exc))
    return TestMailOut(mail_sent=True, detail="Test e-mail sent.")


@router.get("", response_model=list[UserOut])
def list_users(
    q: str | None = Query(default=None, max_length=120),
    role: str | None = Query(default=None),
    album_id: int | None = Query(default=None),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    query = db.query(User).options()
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                User.username.like(term),
                User.display_name.like(term),
                User.email.like(term),
            )
        )
    if role in ("admin", "editor", "viewer"):
        query = query.filter(User.role == role)
    if album_id is not None:
        query = query.filter(User.album_id == album_id)
    users = query.order_by(User.role.asc(), User.display_name.asc()).all()
    return [user_out(user) for user in users]


@router.post("", response_model=UserInviteOut, status_code=201)
def create_user(
    payload: UserCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserInviteOut:
    username = payload.username.strip()
    existing = (
        db.query(User).filter(func.lower(User.username) == username.lower()).first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="That username is already taken.")

    email = _validate_email(payload.email)
    if not email:
        raise HTTPException(
            status_code=400,
            detail="An e-mail address is required to send the invitation.",
        )
    duplicate = db.query(User).filter(func.lower(User.email) == email.lower()).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="That e-mail address is already in use.")

    album_id = payload.album_id
    if payload.role == "admin":
        album_id = None
    else:
        if album_id is None:
            raise HTTPException(
                status_code=400,
                detail="Members and viewers must be assigned to an album.",
            )
        _check_album(db, album_id)

    token = create_activation_token()
    user = User(
        username=username,
        email=email,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(secrets.token_urlsafe(32)),
        role=payload.role,
        album_id=album_id,
        is_active=False,
        activation_token_hash=hash_activation_token(token),
        activation_expires_at=_activation_expiry(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    mail_sent, detail = _send_invitation(user, token)
    return UserInviteOut(user=user_out(user), mail_sent=mail_sent, detail=detail)


@router.post("/{user_id}/invitation", response_model=UserInviteOut)
def resend_invitation(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserInviteOut:
    user = db.query(User).filter(User.id == user_id).with_for_update().first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.is_active or not user.activation_token_hash:
        raise HTTPException(status_code=400, detail="This account is not waiting for activation.")
    if not user.email:
        raise HTTPException(
            status_code=400,
            detail="Add an e-mail address before sending an invitation.",
        )

    token = create_activation_token()
    user.activation_token_hash = hash_activation_token(token)
    user.activation_expires_at = _activation_expiry()
    user.is_active = False
    db.commit()
    db.refresh(user)
    mail_sent, detail = _send_invitation(user, token)
    return UserInviteOut(user=user_out(user), mail_sent=mail_sent, detail=detail)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserOut:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if payload.email is not None:
        email = _validate_email(payload.email)
        if email:
            duplicate = (
                db.query(User)
                .filter(func.lower(User.email) == email.lower(), User.id != user.id)
                .first()
            )
            if duplicate:
                raise HTTPException(status_code=409, detail="That e-mail address is already in use.")
        if user.activation_token_hash and email != user.email:
            if not email:
                raise HTTPException(status_code=400, detail="An e-mail address is required to send the invitation.")
            # A link mailed to the previous address must no longer activate it.
            user.activation_expires_at = datetime.utcnow()
        user.email = email
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()
    if user.activation_token_hash and (payload.password or payload.is_active is True):
        raise HTTPException(
            status_code=400,
            detail="This account is waiting for activation. Resend the invitation.",
        )
    if payload.password:
        user.password_hash = hash_password(payload.password)

    new_role = payload.role or user.role
    new_active = user.is_active if payload.is_active is None else payload.is_active

    if user.id == admin.id:
        if new_role != "admin":
            raise HTTPException(status_code=400, detail="You cannot remove your own admin role.")
        if not new_active:
            raise HTTPException(status_code=400, detail="You cannot disable your own account.")

    if user.role == "admin" and user.is_active and (new_role != "admin" or not new_active):
        if _active_admin_count(db, exclude_id=user.id) < 1:
            raise HTTPException(
                status_code=400, detail="At least one active administrator must remain."
            )

    if new_role == "admin":
        user.album_id = None
    else:
        target_album = user.album_id
        if "album_id" in payload.model_fields_set:
            target_album = payload.album_id
        if target_album is None:
            raise HTTPException(
                status_code=400,
                detail="Members and viewers must be assigned to an album.",
            )
        user.album_id = _check_album(db, target_album)

    user.role = new_role
    user.is_active = new_active
    db.commit()
    db.refresh(user)
    return user_out(user)


@router.delete("/{user_id}", response_model=MessageOut)
def delete_user(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> MessageOut:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account.")
    if user.role == "admin" and user.is_active and _active_admin_count(db, exclude_id=user.id) < 1:
        raise HTTPException(status_code=400, detail="At least one active administrator must remain.")

    db.query(Photo).filter(Photo.uploaded_by == user.id).update(
        {Photo.uploaded_by: None}, synchronize_session=False
    )
    db.query(Category).filter(Category.created_by == user.id).update(
        {Category.created_by: None}, synchronize_session=False
    )
    db.delete(user)
    db.commit()
    return MessageOut(detail="User deleted.")
