"""Helpers that turn ORM rows into API response shapes."""
from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from .models import Album, Category, Photo, User
from .schemas import AlbumOut, CategoryOut, PhotoOut, UserOut


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        album_id=user.album_id,
        album_name=user.album.name if user.album else None,
        is_active=user.is_active,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


def photo_out(
    photo: Photo,
    category_name: str | None = None,
    uploader_name: str | None = None,
) -> PhotoOut:
    if category_name is None and photo.category is not None:
        category_name = photo.category.name
    if uploader_name is None and photo.uploader is not None:
        uploader_name = photo.uploader.display_name
    return PhotoOut(
        id=photo.id,
        album_id=photo.album_id,
        category_id=photo.category_id,
        category_name=category_name,
        title=photo.title,
        description=photo.description,
        tags=photo.tags,
        original_name=photo.original_name,
        mime_type=photo.mime_type,
        is_live_photo=bool(photo.motion_display_key) and not photo.mime_type.startswith("video/"),
        is_video=photo.mime_type.startswith("video/"),
        duration_seconds=photo.duration_seconds,
        motion_original_name=photo.motion_original_name,
        size_bytes=photo.size_bytes,
        width=photo.width,
        height=photo.height,
        taken_at=photo.taken_at,
        latitude=photo.latitude,
        longitude=photo.longitude,
        iso=photo.iso,
        exposure_time=photo.exposure_time,
        aperture=photo.aperture,
        lens=photo.lens,
        uploaded_by=photo.uploaded_by,
        uploader_name=uploader_name,
        created_at=photo.created_at,
        updated_at=photo.updated_at,
    )


def album_out(db: Session, album: Album) -> AlbumOut:
    photo_count = db.query(func.count(Photo.id)).filter(Photo.album_id == album.id).scalar() or 0
    category_count = (
        db.query(func.count(Category.id)).filter(Category.album_id == album.id).scalar() or 0
    )
    member_count = db.query(func.count(User.id)).filter(User.album_id == album.id).scalar() or 0
    latest = (
        db.query(Photo)
        .filter(Photo.album_id == album.id)
        .order_by(Photo.created_at.desc(), Photo.id.desc())
        .first()
    )
    return AlbumOut(
        id=album.id,
        name=album.name,
        slug=album.slug,
        description=album.description,
        accent=album.accent,
        created_at=album.created_at,
        photo_count=photo_count,
        category_count=category_count,
        member_count=member_count,
        cover_photo_id=latest.id if latest else None,
        cover_version=str(int(latest.updated_at.timestamp())) if latest and latest.updated_at else None,
    )


def build_category_tree(db: Session, album_id: int) -> list[CategoryOut]:
    categories = (
        db.query(Category)
        .filter(Category.album_id == album_id)
        .order_by(Category.sort_order.asc(), Category.name.asc())
        .all()
    )
    counts = dict(
        db.query(Photo.category_id, func.count(Photo.id))
        .filter(Photo.album_id == album_id, Photo.category_id.isnot(None))
        .group_by(Photo.category_id)
        .all()
    )

    nodes: dict[int, CategoryOut] = {}
    for category in categories:
        nodes[category.id] = CategoryOut(
            id=category.id,
            album_id=category.album_id,
            parent_id=category.parent_id,
            name=category.name,
            description=category.description,
            sort_order=category.sort_order,
            photo_count=int(counts.get(category.id, 0)),
            total_photos=0,
            children=[],
        )

    roots: list[CategoryOut] = []
    for category in categories:
        node = nodes[category.id]
        if category.parent_id and category.parent_id in nodes:
            nodes[category.parent_id].children.append(node)
        else:
            roots.append(node)

    def accumulate(node: CategoryOut) -> int:
        total = node.photo_count
        for child in node.children:
            total += accumulate(child)
        node.total_photos = total
        return total

    for root in roots:
        accumulate(root)
    return roots


def descendant_ids(db: Session, album_id: int, category_id: int) -> list[int]:
    rows = db.query(Category.id, Category.parent_id).filter(Category.album_id == album_id).all()
    children: dict[int | None, list[int]] = {}
    for cid, parent_id in rows:
        children.setdefault(parent_id, []).append(cid)
    result: list[int] = []
    stack = [category_id]
    while stack:
        current = stack.pop()
        result.append(current)
        stack.extend(children.get(current, []))
    return result


def category_path(db: Session, category: Category) -> list[dict]:
    path: list[dict] = []
    seen: set[int] = set()
    current: Category | None = category
    while current is not None and current.id not in seen:
        seen.add(current.id)
        path.append({"id": current.id, "name": current.name})
        current = db.get(Category, current.parent_id) if current.parent_id else None
    path.reverse()
    return path
