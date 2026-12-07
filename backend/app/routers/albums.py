from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import ensure_album_access, get_current_user, require_admin, require_editor
from ..media import delete_album_files
from ..models import Album, Category, Photo, User
from ..schemas import AlbumCoverUpdate, AlbumCreate, AlbumOut, AlbumUpdate, CategoryOut, MessageOut
from ..serializers import album_out, build_category_tree

router = APIRouter(prefix="/albums", tags=["albums"])

ACCENTS = {"pink", "yellow", "green", "blue", "purple", "orange"}


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:60] or "album"


def _unique_slug(db: Session, name: str, exclude_id: int | None = None) -> str:
    base = _slugify(name)
    candidate = base
    index = 2
    while True:
        query = db.query(Album).filter(Album.slug == candidate)
        if exclude_id is not None:
            query = query.filter(Album.id != exclude_id)
        if not query.first():
            return candidate
        candidate = f"{base}-{index}"
        index += 1


def _clean_accent(value: str | None) -> str:
    value = (value or "pink").lower()
    return value if value in ACCENTS else "pink"


def _set_thumbnail(db: Session, album: Album, photo_id: int | None) -> None:
    if photo_id is not None:
        photo = db.get(Photo, photo_id)
        if not photo or photo.album_id != album.id:
            raise HTTPException(status_code=400, detail="Choose a photo from this album.")
    album.thumbnail_photo_id = photo_id


@router.get("", response_model=list[AlbumOut])
def list_albums(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[AlbumOut]:
    query = db.query(Album)
    if user.role != "admin":
        if user.album_id is None:
            return []
        query = query.filter(Album.id == user.album_id)
    albums = query.order_by(Album.created_at.asc(), Album.id.asc()).all()
    return [album_out(db, album) for album in albums]


@router.post("", response_model=AlbumOut, status_code=201)
def create_album(
    payload: AlbumCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AlbumOut:
    album = Album(
        name=payload.name.strip(),
        slug=_unique_slug(db, payload.name),
        description=(payload.description or "").strip() or None,
        accent=_clean_accent(payload.accent),
        created_by=admin.id,
    )
    db.add(album)
    db.commit()
    db.refresh(album)
    return album_out(db, album)


@router.get("/{album_id}", response_model=AlbumOut)
def get_album(
    album_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlbumOut:
    album = ensure_album_access(db, user, album_id)
    return album_out(db, album)


@router.patch("/{album_id}", response_model=AlbumOut)
def update_album(
    album_id: int,
    payload: AlbumUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AlbumOut:
    album = db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found.")
    if "thumbnail_photo_id" in payload.model_fields_set:
        _set_thumbnail(db, album, payload.thumbnail_photo_id)
    if payload.name is not None:
        album.name = payload.name.strip()
        album.slug = _unique_slug(db, payload.name, exclude_id=album.id)
    if payload.description is not None:
        album.description = payload.description.strip() or None
    if payload.accent is not None:
        album.accent = _clean_accent(payload.accent)
    db.commit()
    db.refresh(album)
    return album_out(db, album)


@router.patch("/{album_id}/cover", response_model=AlbumOut)
def update_album_cover(
    album_id: int,
    payload: AlbumCoverUpdate,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> AlbumOut:
    album = ensure_album_access(db, user, album_id, write=True)
    _set_thumbnail(db, album, payload.thumbnail_photo_id)
    db.commit()
    db.refresh(album)
    return album_out(db, album)


@router.delete("/{album_id}", response_model=MessageOut)
def delete_album(
    album_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> MessageOut:
    album = db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found.")
    db.delete(album)
    db.commit()
    delete_album_files(album_id)
    return MessageOut(detail="Album deleted.")


@router.get("/{album_id}/tree")
def get_tree(
    album_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ensure_album_access(db, user, album_id)
    tree: list[CategoryOut] = build_category_tree(db, album_id)
    total = db.query(func.count(Photo.id)).filter(Photo.album_id == album_id).scalar() or 0
    uncategorized = (
        db.query(func.count(Photo.id))
        .filter(Photo.album_id == album_id, Photo.category_id.is_(None))
        .scalar()
        or 0
    )
    category_count = (
        db.query(func.count(Category.id)).filter(Category.album_id == album_id).scalar() or 0
    )
    return {
        "tree": tree,
        "total_photos": int(total),
        "uncategorized": int(uncategorized),
        "category_count": int(category_count),
    }
