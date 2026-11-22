from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..deps import get_current_user
from ..models import Album, Category, Photo, User
from ..schemas import StatsOut
from ..serializers import photo_out

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("", response_model=StatsOut)
def get_stats(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> StatsOut:
    is_admin = user.role == "admin"

    photo_query = db.query(Photo)
    category_query = db.query(Category)
    album_query = db.query(Album)
    if not is_admin:
        if user.album_id is None:
            return StatsOut()
        photo_query = photo_query.filter(Photo.album_id == user.album_id)
        category_query = category_query.filter(Category.album_id == user.album_id)
        album_query = album_query.filter(Album.id == user.album_id)

    recent = (
        photo_query.options(joinedload(Photo.category), joinedload(Photo.uploader))
        .order_by(Photo.created_at.desc(), Photo.id.desc())
        .limit(8)
        .all()
    )

    stats = StatsOut(
        albums=album_query.count(),
        photos=photo_query.count(),
        categories=category_query.count(),
        storage_bytes=int(photo_query.with_entities(func.coalesce(func.sum(Photo.size_bytes), 0)).scalar() or 0),
        recent=[photo_out(photo) for photo in recent],
    )

    if is_admin:
        stats.users = db.query(func.count(User.id)).scalar() or 0
        stats.admins = (
            db.query(func.count(User.id)).filter(User.role == "admin").scalar() or 0
        )
        stats.editors = (
            db.query(func.count(User.id)).filter(User.role == "editor").scalar() or 0
        )
        stats.viewers = (
            db.query(func.count(User.id)).filter(User.role == "viewer").scalar() or 0
        )
    else:
        stats.users = (
            db.query(func.count(User.id)).filter(User.album_id == user.album_id).scalar() or 0
        )
        stats.editors = (
            db.query(func.count(User.id))
            .filter(User.album_id == user.album_id, User.role == "editor")
            .scalar()
            or 0
        )
        stats.viewers = (
            db.query(func.count(User.id))
            .filter(User.album_id == user.album_id, User.role == "viewer")
            .scalar()
            or 0
        )

    return stats
