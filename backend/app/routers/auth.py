from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import (
    ActivationIn,
    ActivationInfoOut,
    ActivationTokenIn,
    LoginIn,
    MessageOut,
    PasswordChangeIn,
    ProfileUpdate,
    TokenOut,
    UserOut,
)
from ..security import (
    create_access_token,
    hash_activation_token,
    hash_password,
    verify_password,
)
from ..serializers import user_out

router = APIRouter(prefix="/auth", tags=["auth"])


def _activation_user(db: Session, token: str, *, lock: bool = False) -> User:
    query = (
        db.query(User)
        .filter(User.activation_token_hash == hash_activation_token(token))
    )
    if lock:
        query = query.with_for_update()
    user = query.first()
    if not user or user.is_active or not user.activation_token_hash:
        raise HTTPException(
            status_code=400,
            detail="This activation link is invalid or has already been used.",
        )
    if not user.activation_expires_at or user.activation_expires_at <= datetime.utcnow():
        raise HTTPException(
            status_code=400,
            detail="This activation link has expired. Ask an administrator to resend the invitation.",
        )
    return user


@router.post("/activation-info", response_model=ActivationInfoOut)
def activation_info(payload: ActivationTokenIn, db: Session = Depends(get_db)) -> ActivationInfoOut:
    user = _activation_user(db, payload.token)
    return ActivationInfoOut(
        username=user.username, display_name=user.display_name,
        email=user.email, expires_at=user.activation_expires_at,
    )


@router.post("/activate", response_model=MessageOut)
def activate(payload: ActivationIn, db: Session = Depends(get_db)) -> MessageOut:
    user = _activation_user(db, payload.token, lock=True)
    user.password_hash = hash_password(payload.password)
    user.is_active = True
    user.activation_token_hash = None
    user.activation_expires_at = None
    db.commit()
    return MessageOut(detail="Your account is activated. You can now sign in.")


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)) -> TokenOut:
    identifier = payload.username.strip().lower()
    user = (
        db.query(User)
        .filter(or_(func.lower(User.username) == identifier, func.lower(User.email) == identifier))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect username or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been disabled.")
    user.last_login_at = datetime.utcnow()
    db.commit()
    db.refresh(user)
    return TokenOut(access_token=create_access_token(user.id, user.role), user=user_out(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return user_out(user)


@router.patch("/profile", response_model=UserOut)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()
    if payload.email is not None:
        email = payload.email.strip() or None
        if email:
            taken = (
                db.query(User)
                .filter(func.lower(User.email) == email.lower(), User.id != user.id)
                .first()
            )
            if taken:
                raise HTTPException(status_code=409, detail="That e-mail address is already in use.")
        user.email = email
    db.commit()
    db.refresh(user)
    return user_out(user)


@router.post("/change-password", response_model=MessageOut)
def change_password(
    payload: PasswordChangeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageOut:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Your current password is incorrect.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="Please choose a different password.")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return MessageOut(detail="Password updated.")
