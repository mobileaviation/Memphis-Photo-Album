from __future__ import annotations

import math
import re
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from ..config import settings
from ..database import get_db
from ..deps import ensure_album_access, get_current_user, require_editor, resolve_album_id
from ..media import ImageError, absolute_media_path, delete_photo_files, store_image
from ..models import Category, Photo, User
from ..schemas import (
    BulkDeleteIn,
    BulkMoveIn,
    MessageOut,
    PhotoOut,
    PhotoPage,
    PhotoUpdate,
    UploadResult,
)
from ..serializers import descendant_ids, photo_out
from ..notifications import notify_upload

router = APIRouter(prefix="/photos", tags=["photos"])

SORTS = {"newest", "oldest", "name", "taken"}
CACHE_HEADERS = {"Cache-Control": "private, max-age=31536000, immutable"}


def _get_photo(db: Session, photo_id: int) -> Photo:
    photo = (
        db.query(Photo)
        .options(joinedload(Photo.category), joinedload(Photo.uploader))
        .filter(Photo.id == photo_id)
        .first()
    )
    if not photo:
        raise HTTPException(status_code=404, detail="Photo not found.")
    return photo


def _validate_category(db: Session, album_id: int, category_id: int | None) -> Category | None:
    if category_id is None:
        return None
    category = db.get(Category, category_id)
    if not category or category.album_id != album_id:
        raise HTTPException(status_code=400, detail="That category does not belong to this album.")
    return category


def _title_from_name(name: str) -> str | None:
    stem = Path(name or "").stem
    cleaned = re.sub(r"[_\-]+", " ", stem).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:200] or None


@router.get("", response_model=PhotoPage)
def list_photos(
    album_id: int | None = Query(default=None),
    category_id: int | None = Query(default=None),
    include_descendants: bool = Query(default=True),
    uncategorized: bool = Query(default=False),
    q: str | None = Query(default=None, max_length=200),
    sort: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=48, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PhotoPage:
    album_id = resolve_album_id(db, user, album_id)
    ensure_album_access(db, user, album_id)
    if sort not in SORTS:
        sort = "newest"

    query = (
        db.query(Photo)
        .options(joinedload(Photo.category), joinedload(Photo.uploader))
        .filter(Photo.album_id == album_id)
    )

    if uncategorized:
        query = query.filter(Photo.category_id.is_(None))
    elif category_id is not None:
        category = _validate_category(db, album_id, category_id)
        if include_descendants:
            ids = descendant_ids(db, album_id, category.id)
        else:
            ids = [category.id]
        query = query.filter(Photo.category_id.in_(ids))

    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Photo.title.like(term),
                Photo.description.like(term),
                Photo.original_name.like(term),
                Photo.tags.like(term),
            )
        )

    total = query.order_by(None).count()

    if sort == "oldest":
        query = query.order_by(Photo.created_at.asc(), Photo.id.asc())
    elif sort == "name":
        query = query.order_by(
            func.coalesce(Photo.title, Photo.original_name).asc(), Photo.id.asc()
        )
    elif sort == "taken":
        query = query.order_by(
            Photo.taken_at.is_(None).asc(), Photo.taken_at.desc(), Photo.created_at.desc()
        )
    else:
        query = query.order_by(Photo.created_at.desc(), Photo.id.desc())

    photos = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = math.ceil(total / page_size) if total else 0
    return PhotoPage(
        items=[photo_out(photo) for photo in photos],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("/upload", response_model=UploadResult)
async def upload_photos(
    files: list[UploadFile] = File(...),
    album_id: int | None = Form(default=None),
    category_id: int | None = Form(default=None),
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> UploadResult:
    album_id = resolve_album_id(db, user, album_id)
    ensure_album_access(db, user, album_id, write=True)
    category = _validate_category(db, album_id, category_id)

    if not files:
        raise HTTPException(status_code=400, detail="No files were provided.")
    if len(files) > 60:
        raise HTTPException(status_code=400, detail="Please upload at most 60 photos at a time.")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    created: list[Photo] = []
    failed: list[dict] = []

    for upload in files:
        name = upload.filename or "photo"
        try:
            data = await upload.read(max_bytes + 1)
            if not data:
                failed.append({"name": name, "error": "The file is empty."})
                continue
            if len(data) > max_bytes:
                failed.append(
                    {"name": name, "error": f"File is larger than {settings.max_upload_mb} MB."}
                )
                continue
            stored = store_image(data, album_id, name)
            photo = Photo(
                album_id=album_id,
                category_id=category.id if category else None,
                uploaded_by=user.id,
                title=_title_from_name(name),
                **stored,
            )
            db.add(photo)
            created.append(photo)
        except ImageError as exc:
            failed.append({"name": name, "error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive
            failed.append({"name": name, "error": f"Could not process this file: {exc}"})
        finally:
            await upload.close()

    if created:
        db.flush()
        notify_upload(db, album_id, category.id if category else None, user, len(created), first_photo_id=created[0].id)
        db.commit()
        for photo in created:
            db.refresh(photo)

    return UploadResult(
        uploaded=len(created),
        failed=failed,
        photos=[
            photo_out(photo, category_name=category.name if category else None, uploader_name=user.display_name)
            for photo in created
        ],
    )


@router.post("/bulk-move", response_model=MessageOut)
def bulk_move(
    payload: BulkMoveIn,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> MessageOut:
    photos = db.query(Photo).filter(Photo.id.in_(payload.photo_ids)).all()
    if len(photos) != len(set(payload.photo_ids)):
        raise HTTPException(status_code=404, detail="One or more photos could not be found.")
    album_ids = {photo.album_id for photo in photos}
    if len(album_ids) != 1:
        raise HTTPException(status_code=400, detail="Photos must belong to a single album.")
    album_id = album_ids.pop()
    ensure_album_access(db, user, album_id, write=True)
    category = _validate_category(db, album_id, payload.category_id)

    for photo in photos:
        photo.category_id = category.id if category else None
    db.commit()
    destination = category.name if category else "Uncategorized"
    return MessageOut(detail=f"Moved {len(photos)} photo(s) to {destination}.")


@router.post("/bulk-delete", response_model=MessageOut)
def bulk_delete(
    payload: BulkDeleteIn,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> MessageOut:
    photos = db.query(Photo).filter(Photo.id.in_(payload.photo_ids)).all()
    if len(photos) != len(set(payload.photo_ids)):
        raise HTTPException(status_code=404, detail="One or more photos could not be found.")
    album_ids = {photo.album_id for photo in photos}
    if len(album_ids) != 1:
        raise HTTPException(status_code=400, detail="Photos must belong to a single album.")
    ensure_album_access(db, user, album_ids.pop(), write=True)

    for photo in photos:
        delete_photo_files(photo)
        db.delete(photo)
    db.commit()
    return MessageOut(detail=f"Deleted {len(photos)} photo(s).")


@router.get("/{photo_id}", response_model=PhotoOut)
def get_photo(
    photo_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PhotoOut:
    photo = _get_photo(db, photo_id)
    ensure_album_access(db, user, photo.album_id)
    return photo_out(photo)


@router.patch("/{photo_id}", response_model=PhotoOut)
def update_photo(
    photo_id: int,
    payload: PhotoUpdate,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> PhotoOut:
    photo = _get_photo(db, photo_id)
    ensure_album_access(db, user, photo.album_id, write=True)

    if "title" in payload.model_fields_set:
        photo.title = (payload.title or "").strip() or None
    if "description" in payload.model_fields_set:
        photo.description = (payload.description or "").strip() or None
    if "tags" in payload.model_fields_set:
        photo.tags = (payload.tags or "").strip() or None
    if "taken_at" in payload.model_fields_set:
        photo.taken_at = payload.taken_at
    if "category_id" in payload.model_fields_set:
        category = _validate_category(db, photo.album_id, payload.category_id)
        photo.category_id = category.id if category else None

    db.commit()
    db.refresh(photo)
    return photo_out(photo)


@router.delete("/{photo_id}", response_model=MessageOut)
def delete_photo(
    photo_id: int,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> MessageOut:
    photo = _get_photo(db, photo_id)
    ensure_album_access(db, user, photo.album_id, write=True)
    delete_photo_files(photo)
    db.delete(photo)
    db.commit()
    return MessageOut(detail="Photo deleted.")


@router.get("/{photo_id}/thumb")
def photo_thumb(
    photo_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    photo = _get_photo(db, photo_id)
    ensure_album_access(db, user, photo.album_id)
    return _serve(photo.thumb_key, "image/jpeg")


@router.get("/{photo_id}/display")
def photo_display(
    photo_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    photo = _get_photo(db, photo_id)
    ensure_album_access(db, user, photo.album_id)
    return _serve(photo.display_key, "image/jpeg")


@router.get("/{photo_id}/original")
def photo_original(
    photo_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    photo = _get_photo(db, photo_id)
    ensure_album_access(db, user, photo.album_id)
    path = absolute_media_path(photo.storage_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Image file is missing from storage.")
    return FileResponse(
        path,
        media_type=photo.mime_type,
        filename=photo.original_name,
        headers={"Cache-Control": "private, max-age=86400"},
    )


def _serve(key: str, media_type: str) -> FileResponse:
    path = absolute_media_path(key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Image file is missing from storage.")
    return FileResponse(path, media_type=media_type, headers=CACHE_HEADERS)
