"""Pydantic request / response schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal["admin", "editor", "viewer"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth / users
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=200)


class UserOut(ORMModel):
    id: int
    username: str
    email: str | None = None
    display_name: str
    role: str
    album_id: int | None = None
    album_name: str | None = None
    is_active: bool
    invitation_pending: bool = False
    activation_expires_at: datetime | None = None
    created_at: datetime | None = None
    last_login_at: datetime | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    email: str = Field(min_length=3, max_length=255)
    display_name: str = Field(min_length=1, max_length=120)
    role: Role = "viewer"
    album_id: int | None = None


class UserInviteOut(BaseModel):
    user: UserOut
    mail_sent: bool = True
    detail: str = "Invitation e-mail sent."


class TestMailIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    include_links: bool = True
    plain_text: bool = False
    custom_text: str | None = Field(default=None, max_length=10000)

    @field_validator("custom_text")
    @classmethod
    def validate_custom_text(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Please enter custom message text.")
        return value


class TestMailOut(BaseModel):
    mail_sent: bool
    detail: str


class ActivationInfoOut(BaseModel):
    username: str
    display_name: str
    email: str | None = None
    expires_at: datetime | None = None


class ActivationTokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class ActivationIn(ActivationTokenIn):
    password: str = Field(min_length=8, max_length=200)


class UserUpdate(BaseModel):
    email: str | None = Field(default=None, max_length=255)
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=200)
    role: Role | None = None
    album_id: int | None = None
    is_active: bool | None = None


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=255)


# ---------------------------------------------------------------------- albums
class AlbumOut(ORMModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    accent: str = "pink"
    created_at: datetime | None = None
    photo_count: int = 0
    category_count: int = 0
    member_count: int = 0
    cover_photo_id: int | None = None
    cover_version: str | None = None
    thumbnail_photo_id: int | None = None


class AlbumCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    accent: str = Field(default="pink", max_length=20)


class AlbumUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    accent: str | None = Field(default=None, max_length=20)
    thumbnail_photo_id: int | None = Field(default=None, gt=0)


class AlbumCoverUpdate(BaseModel):
    thumbnail_photo_id: int | None = Field(..., gt=0)


# ------------------------------------------------------------------ categories
class CategoryPreviewPhoto(BaseModel):
    id: int
    version: str | None = None


class CategoryOut(BaseModel):
    id: int
    album_id: int
    parent_id: int | None = None
    name: str
    description: str | None = None
    sort_order: int = 0
    photo_count: int = 0
    total_photos: int = 0
    preview_photos: list[CategoryPreviewPhoto] = Field(default_factory=list)
    thumbnail_photo_ids: list[int] = Field(default_factory=list)
    children: list["CategoryOut"] = Field(default_factory=list)


class CategoryCreate(BaseModel):
    album_id: int
    parent_id: int | None = None
    name: str = Field(min_length=1, max_length=140)
    description: str | None = Field(default=None, max_length=1000)
    sort_order: int = 0


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=140)
    description: str | None = Field(default=None, max_length=1000)
    parent_id: int | None = None
    sort_order: int | None = None
    thumbnail_photo_ids: list[int] | None = Field(default=None, max_length=3)

    @field_validator("thumbnail_photo_ids")
    @classmethod
    def valid_thumbnail_ids(cls, value):
        if value is not None and (any(photo_id < 1 for photo_id in value) or len(set(value)) != len(value)):
            raise ValueError("Choose up to three distinct photos with positive IDs.")
        return value


# ---------------------------------------------------------------------- photos
class PhotoOut(ORMModel):
    id: int
    album_id: int
    category_id: int | None = None
    category_name: str | None = None
    title: str | None = None
    description: str | None = None
    tags: str | None = None
    original_name: str
    mime_type: str
    is_live_photo: bool = False
    is_video: bool = False
    duration_seconds: float | None = None
    motion_original_name: str | None = None
    size_bytes: int
    width: int | None = None
    height: int | None = None
    taken_at: datetime | None = None
    rating: int = 0
    people: list[str] = Field(default_factory=list)
    latitude: float | None = None
    longitude: float | None = None
    iso: int | None = None
    exposure_time: float | None = None
    aperture: float | None = None
    lens: str | None = None
    uploaded_by: int | None = None
    uploader_name: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PhotoPage(BaseModel):
    items: list[PhotoOut]
    total: int
    page: int
    page_size: int
    pages: int


class PhotoUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    tags: str | None = Field(default=None, max_length=300)
    category_id: int | None = None
    taken_at: datetime | None = None
    rating: int | None = Field(default=None, ge=0, le=5)


class BulkMoveIn(BaseModel):
    photo_ids: list[int] = Field(min_length=1, max_length=500)
    category_id: int | None = None


class BulkDeleteIn(BaseModel):
    photo_ids: list[int] = Field(min_length=1, max_length=500)


class MessageOut(BaseModel):
    detail: str


class UploadResult(BaseModel):
    uploaded: int
    failed: list[dict] = Field(default_factory=list)
    photos: list[PhotoOut] = Field(default_factory=list)


# ----------------------------------------------------------------------- stats
class StatsOut(BaseModel):
    albums: int = 0
    photos: int = 0
    categories: int = 0
    users: int = 0
    viewers: int = 0
    editors: int = 0
    admins: int = 0
    storage_bytes: int = 0
    recent: list[PhotoOut] = Field(default_factory=list)
