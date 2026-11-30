"""Local face-region detection only. Identity labels are exclusively user supplied."""
from __future__ import annotations

import asyncio
import logging

from PIL import Image
from sqlalchemy import update

from .database import SessionLocal
from .media import absolute_media_path
from .models import FaceScan, Photo, PhotoFace, Person, PhotoPerson

log = logging.getLogger("photoalbum.faces")


def detector_available():
    try:
        import cv2
        return not cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml").empty()
    except Exception:
        return False


def detect_regions(path):
    import cv2
    import numpy as np
    cv2.setNumThreads(1)
    classifier = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    if classifier.empty():
        raise RuntimeError("Face detector unavailable")
    with Image.open(path) as source:
        image = source.convert("RGB")
        image.thumbnail((1400, 1400))
        gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
        boxes = classifier.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(24, 24))
        w, h = image.size
        return [(int(x) / w, int(y) / h, int(bw) / w, int(bh) / h) for x, y, bw, bh in boxes[:100]]


def enqueue_scan(db, photo):
    if photo.mime_type.startswith("video/"):
        return False
    scan = db.get(FaceScan, photo.id)
    if scan and scan.status in ("queued", "running"):
        return False
    if scan:
        scan.status, scan.error = "queued", None
    else:
        db.add(FaceScan(photo_id=photo.id, status="queued"))
    return True


def overlap(a, b):
    """Spatial overlap avoids duplicate regions on retries; never compares identity."""
    x, y, w, h = a
    bx, by, bw, bh = b
    area = max(0, min(x + w, bx + bw) - max(x, bx)) * max(0, min(y + h, by + bh) - max(y, by))
    return area / max(w * h + bw * bh - area, 1e-10)


def process_next_scan():
    with SessionLocal() as db:
        scan = db.query(FaceScan).filter_by(status="queued").order_by(FaceScan.photo_id).first()
        if not scan:
            return False
        photo_id = scan.photo_id
        claimed = db.execute(update(FaceScan).where(FaceScan.photo_id == photo_id, FaceScan.status == "queued").values(status="running"))
        db.commit()
        if not claimed.rowcount:
            return True
        photo = db.get(Photo, photo_id)
        if not photo:
            return True
        key = photo.display_key
    try:
        regions = detect_regions(absolute_media_path(key))
        with SessionLocal() as db:
            photo = db.get(Photo, photo_id)
            scan = db.get(FaceScan, photo_id)
            if not photo or not scan:
                return True
            existing = db.query(PhotoFace).filter_by(photo_id=photo_id).all()
            for region in regions:
                if any(overlap(region, (face.x, face.y, face.width, face.height)) >= 0.35 for face in existing):
                    continue
                face = PhotoFace(photo_id=photo_id, x=region[0], y=region[1], width=region[2], height=region[3])
                db.add(face)
                existing.append(face)
            scan.status, scan.error = "done", None
            db.commit()
    except Exception:
        log.warning("Face detection failed for photo %s", photo_id)
        with SessionLocal() as db:
            scan = db.get(FaceScan, photo_id)
            if scan:
                scan.status = "failed"
                scan.error = "Face detection failed. Check the detector installation and image availability, then retry."
                db.commit()
    return True


def initialize_face_scans():
    with SessionLocal() as db:
        db.query(FaceScan).filter_by(status="running").update({"status": "queued"})
        db.commit()


async def run_face_worker(stop):
    while not stop.is_set():
        try:
            worked = await asyncio.to_thread(process_next_scan)
        except Exception:
            log.warning("Face detection queue temporarily unavailable")
            worked = False
        await asyncio.sleep(0.2 if worked else 2)


def find_or_create_person(db, album_id, name):
    name = " ".join(name.split())[:160]
    key = name.casefold()
    # Serialize creation/assignment within an album, including concurrent requests.
    from .models import Album
    db.query(Album).filter_by(id=album_id).with_for_update().one()
    person = db.query(Person).filter_by(album_id=album_id, name_key=key).first()
    if not person:
        person = Person(album_id=album_id, name=name, name_key=key)
        db.add(person)
        db.flush()
    return person


def import_people_labels(db, photo, names):
    """Preserve explicit source names only; no face detection on imported media."""
    for name in dict.fromkeys(names[:100]):
        person = find_or_create_person(db, photo.album_id, name)
        if not db.get(PhotoPerson, (photo.id, person.id)):
            db.add(PhotoPerson(photo_id=photo.id, person_id=person.id))
            db.flush()
