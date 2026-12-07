from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import ensure_album_access, require_editor
from ..models import Category, Photo, User
from ..schemas import CategoryCreate, CategoryUpdate, MessageOut
from ..serializers import category_path, descendant_ids

router = APIRouter(prefix="/categories", tags=["categories"])


def _get_category(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Category not found.")
    return category


def _ensure_unique_name(
    db: Session, album_id: int, parent_id: int | None, name: str, exclude_id: int | None = None
) -> None:
    query = db.query(Category).filter(
        Category.album_id == album_id,
        func.lower(Category.name) == name.lower(),
    )
    if parent_id is None:
        query = query.filter(Category.parent_id.is_(None))
    else:
        query = query.filter(Category.parent_id == parent_id)
    if exclude_id is not None:
        query = query.filter(Category.id != exclude_id)
    if query.first():
        raise HTTPException(
            status_code=409, detail="A category with that name already exists at this level."
        )


@router.post("", status_code=201)
def create_category(
    payload: CategoryCreate,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> dict:
    ensure_album_access(db, user, payload.album_id, write=True)
    parent = None
    if payload.parent_id is not None:
        parent = _get_category(db, payload.parent_id)
        if parent.album_id != payload.album_id:
            raise HTTPException(status_code=400, detail="Parent category belongs to another album.")
    name = payload.name.strip()
    _ensure_unique_name(db, payload.album_id, parent.id if parent else None, name)

    sort_order = payload.sort_order
    if sort_order == 0:
        max_order = (
            db.query(func.max(Category.sort_order))
            .filter(
                Category.album_id == payload.album_id,
                Category.parent_id == (parent.id if parent else None),
            )
            .scalar()
            or 0
        )
        sort_order = int(max_order) + 1

    category = Category(
        album_id=payload.album_id,
        parent_id=parent.id if parent else None,
        name=name,
        description=(payload.description or "").strip() or None,
        sort_order=sort_order,
        created_by=user.id,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return {
        "id": category.id,
        "album_id": category.album_id,
        "parent_id": category.parent_id,
        "name": category.name,
        "description": category.description,
        "sort_order": category.sort_order,
    }


@router.patch("/{category_id}")
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> dict:
    category = _get_category(db, category_id)
    ensure_album_access(db, user, category.album_id, write=True)

    if "thumbnail_photo_ids" in payload.model_fields_set:
        thumbnail_ids = payload.thumbnail_photo_ids or []
        if thumbnail_ids:
            allowed_categories = descendant_ids(db, category.album_id, category.id)
            valid = db.query(Photo.id).filter(
                Photo.id.in_(thumbnail_ids), Photo.album_id == category.album_id,
                Photo.category_id.in_(allowed_categories)).all()
            if len(valid) != len(thumbnail_ids):
                raise HTTPException(status_code=400, detail="Choose photos from this category or its subcategories.")

    new_parent_id = category.parent_id
    if "parent_id" in payload.model_fields_set:
        new_parent_id = payload.parent_id
        if new_parent_id == category.id:
            raise HTTPException(status_code=400, detail="A category cannot be its own parent.")
        if new_parent_id is not None:
            parent = _get_category(db, new_parent_id)
            if parent.album_id != category.album_id:
                raise HTTPException(status_code=400, detail="Parent belongs to another album.")
            if parent.id in descendant_ids(db, category.album_id, category.id):
                raise HTTPException(
                    status_code=400, detail="You cannot move a category inside its own subtree."
                )

    new_name = category.name
    if payload.name is not None:
        new_name = payload.name.strip()
        if not new_name:
            raise HTTPException(status_code=400, detail="Category name cannot be empty.")
    if new_name != category.name or new_parent_id != category.parent_id:
        _ensure_unique_name(
            db, category.album_id, new_parent_id, new_name, exclude_id=category.id
        )

    if "thumbnail_photo_ids" in payload.model_fields_set:
        category.thumbnail_photo_ids = payload.thumbnail_photo_ids or None
    category.name = new_name
    if "description" in payload.model_fields_set:
        category.description = (payload.description or "").strip() or None
    if "sort_order" in payload.model_fields_set and payload.sort_order is not None:
        category.sort_order = payload.sort_order
    if new_parent_id != category.parent_id:
        category.parent_id = new_parent_id
        max_order = (
            db.query(func.max(Category.sort_order))
            .filter(
                Category.album_id == category.album_id,
                Category.parent_id == new_parent_id,
                Category.id != category.id,
            )
            .scalar()
            or 0
        )
        category.sort_order = int(max_order) + 1

    db.commit()
    db.refresh(category)
    return {
        "id": category.id,
        "album_id": category.album_id,
        "parent_id": category.parent_id,
        "name": category.name,
        "description": category.description,
        "sort_order": category.sort_order,
        "thumbnail_photo_ids": category.thumbnail_photo_ids or [],
    }


@router.delete("/{category_id}", response_model=MessageOut)
def delete_category(
    category_id: int,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> MessageOut:
    category = _get_category(db, category_id)
    ensure_album_access(db, user, category.album_id, write=True)

    ids = descendant_ids(db, category.album_id, category.id)
    moved = (
        db.query(Photo)
        .filter(Photo.category_id.in_(ids))
        .update({Photo.category_id: category.parent_id}, synchronize_session=False)
    )
    db.query(Category).filter(Category.id.in_(ids)).delete(synchronize_session=False)
    db.commit()
    detail = "Category deleted."
    if moved:
        destination = "the parent category" if category.parent_id else "Uncategorized"
        detail = f"Category deleted. {moved} photo(s) moved to {destination}."
    return MessageOut(detail=detail)


@router.get("/{category_id}/path")
def get_category_path(
    category_id: int,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
) -> dict:
    category = _get_category(db, category_id)
    ensure_album_access(db, user, category.album_id)
    return {"path": category_path(db, category)}
