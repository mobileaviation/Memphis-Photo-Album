from __future__ import annotations

import io
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from PIL import Image
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import ensure_album_access, get_current_user, require_admin, require_editor
from ..faces import (auto_confirm_faces, detector_available, enqueue_scan, face_suggestions,
                     find_or_create_person, recognition_available)
from ..media import absolute_media_path
from ..models import Album, Category, FaceScan, Person, Photo, PhotoFace, PhotoPerson, User
from ..serializers import descendant_ids

router = APIRouter(tags=["face-detection"])


class PersonName(BaseModel):
    name: str = Field(min_length=1, max_length=160)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = " ".join(value.split())
        if not value:
            raise ValueError("Enter a name.")
        return value


class CreatePerson(PersonName):
    album_id: int = Field(gt=0)


class ScanIn(BaseModel):
    album_id: int = Field(gt=0)
    photo_ids: list[int] = Field(default_factory=list, max_length=100)
    category_id: int | None = None
    include_descendants: bool = True
    uncategorized: bool = False


class AssignIn(BaseModel):
    person_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=1, max_length=160)
    dismissed: bool = False

    @model_validator(mode="after")
    def validate_choice(self):
        if self.name is not None:
            self.name = PersonName(name=self.name).name
        if self.name and self.person_id:
            raise ValueError("Choose an existing person or enter a new name.")
        if self.dismissed and (self.name or self.person_id):
            raise ValueError("A dismissed region cannot be assigned.")
        return self


class ReferenceIn(BaseModel):
    enabled: bool


class BoxIn(BaseModel):
    x: float = Field(ge=0, lt=1)
    y: float = Field(ge=0, lt=1)
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def inside_image(self):
        if self.x + self.width > 1.000001 or self.y + self.height > 1.000001:
            raise ValueError("The face crop must stay inside the photo.")
        return self


def face_out(face):
    return {"id": face.id, "photo_id": face.photo_id, "person_id": face.person_id,
            "name": face.person.name if face.person else None, "is_reference": face.is_reference,
            "dismissed": face.dismissed, "x": face.x, "y": face.y,
            "width": face.width, "height": face.height}


def scoped_photos(db, album_id, category_id=None, photo_ids=None, include_descendants=True, uncategorized=False):
    query = db.query(Photo).filter(Photo.album_id == album_id)
    if category_id is not None:
        category = db.get(Category, category_id)
        if not category or category.album_id != album_id:
            raise HTTPException(404, "Category not found.")
        ids = descendant_ids(db, album_id, category_id) if include_descendants else [category_id]
        query = query.filter(Photo.category_id.in_(ids))
    if photo_ids:
        query = query.filter(Photo.id.in_(photo_ids))
    if uncategorized:
        query = query.filter(Photo.category_id.is_(None))
    return query


def get_face(db, face_id, user, write=False):
    face = db.get(PhotoFace, face_id)
    if not face:
        raise HTTPException(404, "Face region not found.")
    photo = db.get(Photo, face.photo_id)
    ensure_album_access(db, user, photo.album_id, write=write)
    if write:
        db.query(Album).filter_by(id=photo.album_id).with_for_update().one()
        db.refresh(face)
    return face, photo


@router.post("/faces/scan", status_code=202)
def start_scan(payload: ScanIn, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    ensure_album_access(db, user, payload.album_id, write=True)
    if not detector_available():
        raise HTTPException(503, "Face detector unavailable. Install the backend requirements and restart the API.")
    # Album lock prevents duplicate enqueue requests in concurrent HTTP uploads/scans.
    db.query(Album).filter_by(id=payload.album_id).with_for_update().one()
    photos = scoped_photos(db, payload.album_id, payload.category_id, payload.photo_ids,
                           payload.include_descendants, payload.uncategorized).limit(10001).all()
    if payload.photo_ids and len(photos) != len(set(payload.photo_ids)):
        raise HTTPException(404, "One or more photos could not be found in this album.")
    if len(photos) > 10000:
        raise HTTPException(400, "Select a smaller category (at most 10000 photos).")
    queued = sum(enqueue_scan(db, photo) for photo in photos)
    db.commit()
    return {"queued": queued}


@router.get("/faces")
def list_faces(album_id: int, category_id: int | None = None,
               photo_ids: list[int] = Query(default=[]), person_id: int | None = None,
               unassigned: bool = False, uncategorized: bool = False,
               page: int = Query(default=1, ge=1),
               user: User = Depends(require_editor), db: Session = Depends(get_db)):
    ensure_album_access(db, user, album_id)
    if len(photo_ids) > 100:
        raise HTTPException(400, "Select at most 100 photos.")
    photos = scoped_photos(db, album_id, category_id, photo_ids, uncategorized=uncategorized)
    ids = photos.with_entities(Photo.id)
    query = db.query(PhotoFace).filter(PhotoFace.photo_id.in_(ids), PhotoFace.dismissed.is_(False))
    if person_id is not None:
        query = query.filter(PhotoFace.person_id == person_id)
    if unassigned:
        query = query.filter(PhotoFace.person_id.is_(None))
    total = query.count()
    items = query.order_by(PhotoFace.id).offset((page - 1) * 60).limit(60).all()
    suggestions = face_suggestions(db, album_id, items)
    payload = []
    for face in items:
        item = face_out(face)
        item["suggestions"] = suggestions.get(face.id, [])
        payload.append(item)
    counts = Counter(status for (status,) in db.query(FaceScan.status).filter(FaceScan.photo_id.in_(ids)).all())
    return {"items": payload, "total": total, "page": page,
            "scans": dict(counts), "detector_available": detector_available(),
            "recognition_available": recognition_available()}


@router.get("/faces/{face_id}/crop")
def face_crop(face_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    face, photo = get_face(db, face_id, user)
    try:
        with Image.open(absolute_media_path(photo.display_key)) as source:
            w, h = source.size
            left, top = int(face.x * w), int(face.y * h)
            box = (left, top, min(w, max(left + 1, int((face.x + face.width) * w))),
                   min(h, max(top + 1, int((face.y + face.height) * h))))
            crop = source.crop(box).convert("RGB")
            crop.thumbnail((320, 320))
            output = io.BytesIO()
            crop.save(output, "JPEG", quality=88)
            output.seek(0)
    except (OSError, ValueError):
        raise HTTPException(404, "Face image unavailable.")
    return StreamingResponse(output, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


@router.patch("/faces/{face_id}")
def assign_face(face_id: int, payload: AssignIn, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    face, photo = get_face(db, face_id, user, write=True)
    person = None
    if payload.name:
        person = find_or_create_person(db, photo.album_id, payload.name)
    elif payload.person_id:
        person = db.get(Person, payload.person_id)
        if not person or person.album_id != photo.album_id:
            raise HTTPException(404, "Person not found in this album.")
    if face.person_id != (person.id if person else None) or payload.dismissed:
        face.is_reference = False
    face.person = person
    face.dismissed = payload.dismissed
    face.label_locked = True
    if person is not None:
        # A newly named face can make other unnamed regions in the album strong
        # enough to label without review.
        db.flush()
        auto_confirm_faces(db, photo.album_id)
    db.commit()
    return face_out(face)


@router.put("/faces/{face_id}/reference")
def set_reference(face_id: int, payload: ReferenceIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    face, _ = get_face(db, face_id, user, write=True)
    if payload.enabled:
        if not face.person_id or face.dismissed:
            raise HTTPException(400, "Assign a person before selecting a reference image.")
        count = db.query(PhotoFace).filter_by(person_id=face.person_id, is_reference=True).count()
        if not face.is_reference and count >= 5:
            raise HTTPException(409, "A person can have at most five reference images.")
    face.is_reference = payload.enabled
    db.commit()
    return face_out(face)


@router.patch("/faces/{face_id}/box")
def edit_box(face_id: int, payload: BoxIn, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    face, _ = get_face(db, face_id, user, write=True)
    for key, value in payload.model_dump().items():
        setattr(face, key, value)
    db.commit()
    return face_out(face)


@router.get("/face-people")
def list_people(album_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_album_access(db, user, album_id)
    people = db.query(Person).filter_by(album_id=album_id).order_by(Person.name).all()
    references = db.query(PhotoFace).join(Photo, Photo.id == PhotoFace.photo_id).filter(
        Photo.album_id == album_id, PhotoFace.is_reference.is_(True), PhotoFace.dismissed.is_(False)).all()
    return [{"id": person.id, "name": person.name,
             "references": [face_out(face) for face in references if face.person_id == person.id]} for person in people]


@router.post("/face-people", status_code=201)
def create_person(payload: CreatePerson, user: User = Depends(require_editor), db: Session = Depends(get_db)):
    ensure_album_access(db, user, payload.album_id, write=True)
    person = find_or_create_person(db, payload.album_id, payload.name)
    db.commit()
    return {"id": person.id, "name": person.name}


@router.patch("/face-people/{person_id}")
def rename_person(person_id: int, payload: PersonName, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    person = db.get(Person, person_id)
    if not person:
        raise HTTPException(404, "Person not found.")
    ensure_album_access(db, user, person.album_id, write=True)
    db.query(Album).filter_by(id=person.album_id).with_for_update().one()
    key = payload.name.casefold()
    if db.query(Person).filter(Person.album_id == person.album_id, Person.name_key == key, Person.id != person.id).first():
        raise HTTPException(409, "A person with this name already exists in the album.")
    person.name, person.name_key = payload.name, key
    db.commit()
    return {"id": person.id, "name": person.name}


@router.delete("/face-people/{person_id}")
def delete_person(person_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    person = db.get(Person, person_id)
    if not person:
        raise HTTPException(404, "Person not found.")
    ensure_album_access(db, user, person.album_id, write=True)
    db.query(Album).filter_by(id=person.album_id).with_for_update().one()
    db.query(PhotoFace).filter_by(person_id=person.id).update(
        {"person_id": None, "is_reference": False, "label_locked": True})
    db.query(PhotoPerson).filter_by(person_id=person.id).delete()
    db.delete(person)
    db.commit()
    return {"detail": "Person removed. Photos are kept."}
