"""Authentication and authorization dependencies."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import Album, User
from .security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    raw = credentials.credentials if credentials else request.query_params.get("token")
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(raw)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = int(payload.get("sub", "0"))
    except (TypeError, ValueError):
        user_id = 0
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="This account is not available.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return user


def require_editor(user: User = Depends(get_current_user)) -> User:
    if user.role not in ("admin", "editor"):
        raise HTTPException(status_code=403, detail="You do not have permission to make changes.")
    return user


def ensure_album_access(db: Session, user: User, album_id: int, write: bool = False) -> Album:
    album = db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found.")
    if user.role != "admin" and user.album_id != album.id:
        raise HTTPException(status_code=403, detail="This album is not assigned to you.")
    if write and user.role not in ("admin", "editor"):
        raise HTTPException(status_code=403, detail="Viewers cannot modify this album.")
    return album


def resolve_album_id(db: Session, user: User, album_id: int | None) -> int:
    """Admin may target any album; other roles are pinned to their own album."""
    if user.role == "admin":
        if album_id is None:
            raise HTTPException(status_code=400, detail="Please choose an album.")
        return album_id
    if user.album_id is None:
        raise HTTPException(status_code=403, detail="No album has been assigned to your account yet.")
    if album_id is not None and album_id != user.album_id:
        raise HTTPException(status_code=403, detail="This album is not assigned to you.")
    return user.album_id
