"""Helpers that turn ORM rows into API response shapes."""
from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from .models import Album, Category, Photo, User
from .schemas import AlbumOut, CategoryOut, CategoryPreviewPhoto, PhotoOut, UserOut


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
        invitation_pending=bool(user.activation_token_hash),
        activation_expires_at=user.activation_expires_at,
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
    if photo.source_author:
        uploader_name = photo.source_author
    elif uploader_name is None and photo.uploader is not None:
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
        rating=photo.rating,
        people=sorted({face.person.name for face in photo.faces if face.person and not face.dismissed}
                      | {link.person.name for link in photo.person_links}),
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
    manual = db.query(Photo).filter(Photo.id == album.thumbnail_photo_id,
                                    Photo.album_id == album.id).first() if album.thumbnail_photo_id else None
    latest = manual or (
        db.query(Photo)
        .filter(Photo.album_id == album.id)
        .order_by(Photo.rating.desc(), Photo.created_at.desc(), Photo.id.desc())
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
        thumbnail_photo_id=manual.id if manual else None,
    )


def build_category_tree(db: Session, album_id: int) -> list[CategoryOut]:
    preview_limit = 3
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

    ranked = (
        db.query(
            Photo.category_id.label("category_id"),
            Photo.id.label("photo_id"),
            Photo.updated_at.label("updated_at"),
            func.row_number()
            .over(
                partition_by=Photo.category_id,
                order_by=(Photo.rating.desc(), Photo.created_at.desc(), Photo.id.desc()),
            )
            .label("preview_rank"),
        )
        .filter(Photo.album_id == album_id, Photo.category_id.isnot(None))
        .subquery()
    )
    preview_rows = (
        db.query(ranked.c.category_id, ranked.c.photo_id, ranked.c.updated_at)
        .filter(ranked.c.preview_rank <= preview_limit)
        .order_by(ranked.c.category_id.asc(), ranked.c.preview_rank.asc())
        .all()
    )
    previews_by_category: dict[int, list[CategoryPreviewPhoto]] = {}
    for category_id, photo_id, updated_at in preview_rows:
        previews_by_category.setdefault(category_id, []).append(
            CategoryPreviewPhoto(
                id=photo_id,
                version=str(int(updated_at.timestamp())) if updated_at else None,
            )
        )

    # Resolve all manual previews in one query. Revalidate subtree membership
    # when reading, so deleted/moved photos never remain stale category covers.
    category_by_id = {category.id: category for category in categories}
    chosen_ids = {photo_id for category in categories for photo_id in (category.thumbnail_photo_ids or [])}
    chosen_photos = {photo.id: photo for photo in db.query(Photo).filter(
        Photo.album_id == album_id, Photo.id.in_(chosen_ids)).all()} if chosen_ids else {}

    def belongs_to_subtree(photo, category_id):
        current = photo.category_id
        seen = set()
        while current in category_by_id and current not in seen:
            if current == category_id:
                return True
            seen.add(current)
            current = category_by_id[current].parent_id
        return False

    manual_previews = {}
    for category in categories:
        selected = [chosen_photos[photo_id] for photo_id in (category.thumbnail_photo_ids or [])
                    if photo_id in chosen_photos and belongs_to_subtree(chosen_photos[photo_id], category.id)]
        manual_previews[category.id] = [CategoryPreviewPhoto(
            id=photo.id, version=str(int(photo.updated_at.timestamp())) if photo.updated_at else None)
            for photo in selected[:preview_limit]]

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
            preview_photos=list(previews_by_category.get(category.id, [])),
            thumbnail_photo_ids=[photo.id for photo in manual_previews[category.id]],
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
        node_previews = list(node.preview_photos)
        for child in node.children:
            total += accumulate(child)
            if len(node_previews) < preview_limit:
                node_previews.extend(
                    child.preview_photos[: preview_limit - len(node_previews)]
                )
        node.total_photos = total
        node.preview_photos = manual_previews[node.id] or node_previews[:preview_limit]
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
