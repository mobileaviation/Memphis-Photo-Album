"""SQLAlchemy models for the photo album application."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Float,
    Index,
    Integer,
    JSON,
    LargeBinary,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

ROLES = ("admin", "editor", "viewer")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="viewer", index=True)
    album_id: Mapped[int | None] = mapped_column(
        ForeignKey("albums.id", ondelete="SET NULL", name="fk_users_album"),
        nullable=True,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    activation_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    activation_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    album: Mapped["Album | None"] = relationship(
        "Album", back_populates="members", foreign_keys=[album_id]
    )
    photos: Mapped[list["Photo"]] = relationship(
        "Photo",
        primaryjoin="Photo.uploaded_by == User.id",
        foreign_keys="Photo.uploaded_by",
        viewonly=True,
    )


class Album(Base):
    __tablename__ = "albums"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), unique=True, index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    accent: Mapped[str] = mapped_column(String(20), nullable=False, default="pink")
    thumbnail_photo_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    members: Mapped[list[User]] = relationship(
        "User", back_populates="album", foreign_keys="User.album_id"
    )
    categories: Mapped[list["Category"]] = relationship(
        "Category",
        back_populates="album",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    photos: Mapped[list["Photo"]] = relationship(
        "Photo",
        back_populates="album",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        Index("ix_categories_album_parent", "album_id", "parent_id"),
        Index("ix_categories_album_sort", "album_id", "sort_order"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    album_id: Mapped[int] = mapped_column(
        ForeignKey("albums.id", ondelete="CASCADE", name="fk_categories_album"),
        nullable=False,
        index=True,
    )
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE", name="fk_categories_parent"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Ordered manual previews; null/empty keeps automatic rated-photo selection.
    thumbnail_photo_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    album: Mapped[Album] = relationship("Album", back_populates="categories")
    parent: Mapped["Category | None"] = relationship(
        "Category", remote_side="Category.id", back_populates="children"
    )
    children: Mapped[list["Category"]] = relationship(
        "Category",
        back_populates="parent",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    photos: Mapped[list["Photo"]] = relationship(
        "Photo", back_populates="category", passive_deletes=True
    )


class Photo(Base):
    __tablename__ = "photos"
    __table_args__ = (
        Index("ix_photos_album_created", "album_id", "created_at"),
        Index("ix_photos_album_category", "album_id", "category_id"),
        Index("ix_photos_album_rating", "album_id", "rating"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    album_id: Mapped[int] = mapped_column(
        ForeignKey("albums.id", ondelete="CASCADE", name="fk_photos_album"),
        nullable=False,
        index=True,
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL", name="fk_photos_category"),
        nullable=True,
        index=True,
    )
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    thumb_key: Mapped[str] = mapped_column(String(255), nullable=False)
    display_key: Mapped[str] = mapped_column(String(255), nullable=False)
    motion_storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    motion_display_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    motion_original_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False, default="image/jpeg")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[str | None] = mapped_column(String(300), nullable=True)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    source_author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    iso: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exposure_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    aperture: Mapped[float | None] = mapped_column(Float, nullable=True)
    lens: Mapped[str | None] = mapped_column(String(255), nullable=True)
    uploaded_by: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    album: Mapped[Album] = relationship("Album", back_populates="photos")
    category: Mapped[Category | None] = relationship("Category", back_populates="photos")
    uploader: Mapped[User | None] = relationship(
        "User",
        primaryjoin="Photo.uploaded_by == User.id",
        foreign_keys=[uploaded_by],
        viewonly=True,
    )
    faces: Mapped[list["PhotoFace"]] = relationship(cascade="all, delete-orphan", passive_deletes=True, lazy="selectin")
    person_links: Mapped[list["PhotoPerson"]] = relationship(cascade="all, delete-orphan", passive_deletes=True, lazy="selectin")


class Person(Base):
    __tablename__ = "photo_people"
    __table_args__ = (Index("uq_photo_people_album_name", "album_id", "name_key", unique=True),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    name_key: Mapped[str] = mapped_column(String(512))


class PhotoPerson(Base):
    """Explicit person labels imported from source metadata, not inferred from faces."""
    __tablename__ = "photo_person_labels"
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("photo_people.id", ondelete="CASCADE"), primary_key=True)
    person: Mapped[Person] = relationship(lazy="joined")


class PhotoFace(Base):
    __tablename__ = "photo_faces"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("photo_people.id", ondelete="SET NULL"), nullable=True, index=True)
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    width: Mapped[float] = mapped_column(Float)
    height: Mapped[float] = mapped_column(Float)
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False)
    is_reference: Mapped[bool] = mapped_column(Boolean, default=False)
    # Set after an automatic or manual label change. The matcher never
    # auto-confirms a locked region again, so a user correction always sticks.
    label_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Local SFace embedding (unit-normalized float32, 128 values). Strong,
    # unambiguous matches may be confirmed automatically; weaker matches remain
    # suggestions until a user confirms them.
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    embedding_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    person: Mapped[Person | None] = relationship(lazy="joined")


class FaceScan(Base):
    """Persistent, bounded work queue; no embeddings or identity matching."""
    __tablename__ = "face_scans"
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id", ondelete="CASCADE"), nullable=False)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    first_photo_id: Mapped[int | None] = mapped_column(ForeignKey("photos.id", ondelete="SET NULL", name="fk_notifications_first_photo"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(String(500), nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    push_processed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    push_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    endpoint_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    p256dh: Mapped[str] = mapped_column(String(128), nullable=False)
    auth: Mapped[str] = mapped_column(String(64), nullable=False)
    locale: Mapped[str] = mapped_column(String(2), nullable=False, default="en", server_default="en")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class PiwigoCategoryMap(Base):
    __tablename__ = "piwigo_category_maps"
    __table_args__ = (Index("uq_piwigo_category_source", "source_key", "album_id", "source_category_id", unique=True),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_key: Mapped[str] = mapped_column(String(64), nullable=False)
    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id", ondelete="CASCADE"), nullable=False)
    source_category_id: Mapped[int] = mapped_column(Integer, nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)


class PiwigoMediaMap(Base):
    __tablename__ = "piwigo_media_maps"
    __table_args__ = (Index("uq_piwigo_media_source", "source_key", "album_id", "source_category_id", "source_image_id", unique=True),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_key: Mapped[str] = mapped_column(String(64), nullable=False)
    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id", ondelete="CASCADE"), nullable=False)
    source_category_id: Mapped[int] = mapped_column(Integer, nullable=False)
    source_image_id: Mapped[int] = mapped_column(Integer, nullable=False)
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), nullable=False)


class PiwigoImportJob(Base):
    __tablename__ = "piwigo_import_jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id", ondelete="CASCADE"), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    category_ids: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    stage: Mapped[str] = mapped_column(String(160), nullable=False, default="Queued")
    categories_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    categories_done: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    items_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    video_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    errors: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notify_users: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    first_photo_id: Mapped[int | None] = mapped_column(ForeignKey("photos.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
