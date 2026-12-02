"""Local face-region detection and on-device matching.

Detection and matching never run in an HTTP request. Named face regions form an
album-scoped gallery. An unnamed region is labelled automatically only when the
best match is both strong (``FACE_AUTO_CONFIRM_THRESHOLD``, 70% by default) and
unambiguous; weaker matches remain suggestions until a user confirms them.
"""
from __future__ import annotations

import asyncio
import logging
import threading
from functools import lru_cache

from PIL import Image
from sqlalchemy import or_, update

from .config import settings
from .database import SessionLocal
from .media import absolute_media_path
from .models import FaceScan, Photo, PhotoFace, Person, PhotoPerson

log = logging.getLogger("photoalbum.faces")

MODEL_VERSION = "sface-2021dec"
DETECTOR_MODEL = "face_detection_yunet_2023mar.onnx"
RECOGNIZER_MODEL = "face_recognition_sface_2021dec.onnx"
EMBEDDING_SIZE = 128
DETECTION_LIMIT = 100
# Cosine similarity between two SFace embeddings. 0.363 is the official SFace
# threshold; the margin rejects ambiguous near-ties between two named people.
MIN_MARGIN = 0.02

_models = threading.Lock()


def _model_path(name):
    return settings.face_model_dir / name


def detector_available():
    try:
        import cv2
        if _model_path(DETECTOR_MODEL).is_file():
            return True
        return not cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml").empty()
    except Exception:
        return False


def recognition_available():
    try:
        if not _model_path(RECOGNIZER_MODEL).is_file():
            return False
        with _models:
            _recognizer(str(_model_path(RECOGNIZER_MODEL)))
        return True
    except Exception:
        return False


@lru_cache(maxsize=4)
def _recognizer(path):
    import cv2
    return cv2.FaceRecognizerSF.create(path, "")


@lru_cache(maxsize=4)
def _yunet(path):
    import cv2
    return cv2.FaceDetectorYN.create(path, "", (320, 320), 0.7, 0.3, 5000)


def _read_bgr(path):
    import cv2
    import numpy as np
    with Image.open(path) as source:
        image = source.convert("RGB")
        image.thumbnail((1400, 1400))
        rgb = np.asarray(image)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _detect_boxes(bgr):
    """Return [(box_px, yunet_row_or_None), ...] with original-image pixels."""
    import cv2
    path = _model_path(DETECTOR_MODEL)
    if path.is_file():
        try:
            with _models:
                detector = _yunet(str(path))
                h, w = bgr.shape[:2]
                detector.setInputSize((w, h))
                _, faces = detector.detect(bgr)
            if faces is None:
                return []
            return [((int(row[0]), int(row[1]), int(row[2]), int(row[3])), row) for row in faces]
        except Exception:
            log.warning("YuNet detector unavailable; falling back to the Haar cascade")
    classifier = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    if classifier.empty():
        raise RuntimeError("Face detector unavailable")
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    boxes = classifier.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(24, 24))
    return [((int(x), int(y), int(bw), int(bh)), None) for x, y, bw, bh in boxes]


def _embed(recognizer, bgr, box, face_row=None):
    import cv2
    import numpy as np
    h, w = bgr.shape[:2]
    if face_row is not None:
        aligned = recognizer.alignCrop(bgr, face_row)
    else:
        x, y, bw, bh = box
        pad = int(0.15 * max(bw, bh))
        left, top = max(0, x - pad), max(0, y - pad)
        right, bottom = min(w, x + bw + pad), min(h, y + bh + pad)
        aligned = cv2.resize(bgr[top:bottom, left:right], (112, 112))
    vector = recognizer.feature(aligned).ravel().astype(np.float32)
    norm = float(np.linalg.norm(vector))
    if norm:
        vector = vector / norm
    return vector.tobytes()


def detect_faces(path):
    """Detect faces and compute embeddings.

    Returns ``[(x, y, width, height, embedding_or_None), ...]`` with normalized
    coordinates. Embeddings are unit-normalized float32 vectors stored as bytes.
    """
    import cv2
    cv2.setNumThreads(1)
    bgr = _read_bgr(path)
    h, w = bgr.shape[:2]
    if not w or not h:
        return []
    recognizer = _recognizer(str(_model_path(RECOGNIZER_MODEL))) if recognition_available() else None
    results = []
    for box, face_row in _detect_boxes(bgr)[:DETECTION_LIMIT]:
        embedding = None
        if recognizer is not None:
            try:
                with _models:
                    embedding = _embed(recognizer, bgr, box, face_row)
            except Exception:
                log.warning("Face embedding failed for one region")
        x, y, bw, bh = box
        results.append((x / w, y / h, bw / w, bh / h, embedding))
    return results


def detect_regions(path):
    """Normalized face boxes only; kept for callers that do not need matching."""
    return [region[:4] for region in detect_faces(path)]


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


def _vector(value):
    if not value:
        return None
    import numpy as np
    vector = np.frombuffer(value, dtype=np.float32)
    if vector.shape != (EMBEDDING_SIZE,):
        return None
    return vector


def _named_gallery(db, album_id):
    """Return ``({person_id: matrix}, {person_id: name})`` for the album gallery."""
    import numpy as np
    candidates = db.query(PhotoFace).join(Photo, Photo.id == PhotoFace.photo_id).filter(
        Photo.album_id == album_id, PhotoFace.person_id.is_not(None),
        PhotoFace.dismissed.is_(False), PhotoFace.embedding_version == MODEL_VERSION,
        PhotoFace.embedding.is_not(None)).all()
    galleries, names = {}, {}
    for candidate in candidates:
        vector = _vector(candidate.embedding)
        if vector is None:
            continue
        galleries.setdefault(candidate.person_id, []).append(vector)
        names[candidate.person_id] = candidate.person.name if candidate.person else ""
    if not galleries:
        return {}, {}
    return {person_id: np.vstack(vectors) for person_id, vectors in galleries.items()}, names


def _best_match(vector, matrices, threshold):
    """Return ``(score, person_id)`` when the best match is strong and clear."""
    import numpy as np
    scores = sorted(((float(np.max(matrix @ vector)), person_id)
                     for person_id, matrix in matrices.items()), reverse=True)
    score, person_id = scores[0]
    if score < threshold:
        return None
    if len(scores) > 1 and score - scores[1][0] < MIN_MARGIN:
        return None
    return score, person_id


def face_suggestions(db, album_id, faces):
    """Best named-person match per unnamed face, or {} when none passes.

    Suggestions are derived at read time from current named regions in the same
    album, so naming or renaming a person immediately affects the review list.
    Matches at or above the auto-confirm threshold are labelled elsewhere and
    are therefore not returned as suggestions.
    """
    if not any(not face.person_id and not face.dismissed and face.embedding_version == MODEL_VERSION
               and face.embedding for face in faces):
        return {}
    matrices, names = _named_gallery(db, album_id)
    if not matrices:
        return {}
    suggestions = {}
    for face in faces:
        if face.person_id or face.dismissed or face.embedding_version != MODEL_VERSION:
            continue
        vector = _vector(face.embedding)
        if vector is None:
            continue
        match = _best_match(vector, matrices, settings.face_match_threshold)
        if match is None:
            continue
        score, person_id = match
        suggestions[face.id] = [{
            "person_id": person_id, "name": names[person_id], "score": round(score, 4),
            "confidence": "strong" if score >= 0.5 else "possible",
        }]
    return suggestions


def auto_confirm_faces(db, album_id, faces=None, limit=None):
    """Assign the best named person to strong, unambiguous unnamed faces.

    Uses the same album-scoped gallery and ambiguity margin as suggestions. Only
    unnamed, non-dismissed regions with a current embedding are eligible. The
    caller is responsible for committing the transaction.
    """
    if faces is None:
        query = db.query(PhotoFace).join(Photo, Photo.id == PhotoFace.photo_id).filter(
            Photo.album_id == album_id, PhotoFace.person_id.is_(None),
            PhotoFace.dismissed.is_(False), PhotoFace.label_locked.is_(False),
            PhotoFace.embedding_version == MODEL_VERSION,
            PhotoFace.embedding.is_not(None)).order_by(PhotoFace.id)
        if limit is not None:
            query = query.limit(limit)
        faces = query.all()
    else:
        faces = [face for face in faces if not face.person_id and not face.dismissed
                 and not face.label_locked and face.embedding_version == MODEL_VERSION
                 and face.embedding]
    if not faces:
        return 0
    matrices, _ = _named_gallery(db, album_id)
    if not matrices:
        return 0
    threshold = max(settings.face_match_threshold, settings.face_auto_confirm_threshold)
    confirmed = 0
    for face in faces:
        vector = _vector(face.embedding)
        if vector is None:
            continue
        match = _best_match(vector, matrices, threshold)
        if match is None:
            continue
        face.person_id = match[1]
        face.label_locked = True
        confirmed += 1
    return confirmed


def auto_confirm_existing_faces(limit=10000):
    """One-time startup sweep for regions detected before auto-confirmation."""
    with SessionLocal() as db:
        album_ids = [album_id for (album_id,) in db.query(Photo.album_id).join(
            PhotoFace, PhotoFace.photo_id == Photo.id).filter(
            PhotoFace.person_id.is_(None), PhotoFace.dismissed.is_(False),
            PhotoFace.label_locked.is_(False), PhotoFace.embedding_version == MODEL_VERSION,
            PhotoFace.embedding.is_not(None)).distinct().all()]
        confirmed = 0
        for album_id in album_ids:
            if confirmed >= limit:
                break
            confirmed += auto_confirm_faces(db, album_id, limit=limit - confirmed)
            db.commit()
        return confirmed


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
        regions = detect_faces(absolute_media_path(key))
        with SessionLocal() as db:
            photo = db.get(Photo, photo_id)
            scan = db.get(FaceScan, photo_id)
            if not photo or not scan:
                return True
            existing = db.query(PhotoFace).filter_by(photo_id=photo_id).all()
            for region in regions:
                box, embedding = region[:4], region[4]
                version = MODEL_VERSION if embedding else None
                match = next((face for face in existing
                              if overlap(box, (face.x, face.y, face.width, face.height)) >= 0.35), None)
                if match is not None:
                    if embedding and (match.embedding is None or match.embedding_version != MODEL_VERSION):
                        match.embedding, match.embedding_version = embedding, MODEL_VERSION
                    continue
                face = PhotoFace(photo_id=photo_id, x=box[0], y=box[1], width=box[2], height=box[3],
                                 embedding=embedding, embedding_version=version)
                db.add(face)
                existing.append(face)
            auto_confirm_faces(db, photo.album_id, existing)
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
        if recognition_available():
            # Legacy regions and embeddings from an older model are recomputed by
            # the normal background queue, one photo at a time.
            stale = db.query(PhotoFace.photo_id).filter(or_(
                PhotoFace.embedding.is_(None),
                PhotoFace.embedding_version.is_(None),
                PhotoFace.embedding_version != MODEL_VERSION)).distinct().limit(10000).all()
            for (photo_id,) in stale:
                photo = db.get(Photo, photo_id)
                if photo:
                    enqueue_scan(db, photo)
        db.commit()


async def run_face_worker(stop):
    try:
        confirmed = await asyncio.to_thread(auto_confirm_existing_faces)
        if confirmed:
            log.info("Auto-confirmed %s existing face labels", confirmed)
    except Exception:
        log.warning("Existing face auto-confirmation failed")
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
