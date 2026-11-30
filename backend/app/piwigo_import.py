"""Administrator import jobs. Credentials/cookies live only in memory, not in job rows."""
from __future__ import annotations

import json
import logging
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from .config import settings
from .database import SessionLocal
from .live_photos import VIDEO_FORMATS
from .media import ImageError, delete_photo_files, store_image
from .models import Album, Category, Photo, PiwigoCategoryMap, PiwigoImportJob, PiwigoMediaMap, User
from .notifications import notify_upload
from .piwigo_client import PiwigoClient, PiwigoError, PiwigoFileError, plain_text, result_list
from .videos import store_video

log = logging.getLogger("photoalbum.piwigo")
ACTIVE = ("queued", "running")
START_LOCK = threading.Lock()
MAX_ITEMS = 10000
_lock = threading.Lock()
_connections = {}
_executor = None
_stop = threading.Event()


@dataclass
class Connection:
    owner_id: int
    client: PiwigoClient
    expires: float
    busy: bool = False


def select_categories(categories: list[dict], identifiers: list[int], include_children: bool) -> list[dict]:
    by_id = {item["id"]: item for item in categories}
    selected = set(identifiers)
    if not selected or not selected <= by_id.keys():
        raise PiwigoError("Select at least one category available to the connected Piwigo account.")
    if include_children:
        children = {}
        for item in categories:
            children.setdefault(item["parent_id"], []).append(item["id"])
        pending = list(selected)
        while pending:
            for child in children.get(pending.pop(), []):
                if child not in selected:
                    selected.add(child)
                    pending.append(child)
    result, state = [], {}

    def visit(identifier, depth=0):
        if depth > 100 or state.get(identifier) == 1:
            raise PiwigoError("Piwigo returned a cyclic or excessively deep category hierarchy.")
        if state.get(identifier) == 2:
            return
        state[identifier] = 1
        parent = by_id[identifier]["parent_id"]
        if parent in selected:
            visit(parent, depth + 1)
        state[identifier] = 2
        result.append(dict(by_id[identifier]))

    for item in categories:
        if item["id"] in selected:
            visit(item["id"])
    depths = {}
    for item in result:
        depths[item["id"]] = depths.get(item["parent_id"], -1) + 1
        item["depth"] = min(depths[item["id"]], 20)
    return result


def remember_connection(owner_id: int, client: PiwigoClient) -> str:
    with _lock:
        for key, value in list(_connections.items()):
            if not value.busy and value.expires < time.monotonic():
                del _connections[key]
        own = [key for key, value in _connections.items() if value.owner_id == owner_id and not value.busy]
        for key in own[:-2]:
            del _connections[key]
        if len(_connections) >= 30:
            raise PiwigoError("Too many Piwigo connections. Try again after an existing import finishes.")
        token = secrets.token_urlsafe(32)
        _connections[token] = Connection(owner_id, client, time.monotonic() + 1800)
        return token


def claim_connection(token: str, owner_id: int) -> Connection:
    with _lock:
        connection = _connections.get(token)
        if not connection or connection.owner_id != owner_id or connection.expires < time.monotonic():
            raise PiwigoError("The Piwigo connection expired. Connect again before starting an import.")
        if connection.busy:
            raise PiwigoError("This Piwigo connection already has an active import.")
        connection.busy = True
        return connection


def release_connection(connection: Connection):
    with _lock:
        connection.busy = False
        connection.expires = time.monotonic() + 1800


def initialize_imports():
    global _executor, _stop
    _stop = threading.Event()
    _executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="piwigo-import")
    with _lock:
        _connections.clear()
    with SessionLocal() as db:
        for job in db.query(PiwigoImportJob).filter(PiwigoImportJob.status.in_(ACTIVE)):
            job.status = "failed"
            job.stage = "Import stopped"
            job.errors = json.dumps([{"file": "", "error": "The server restarted. Reconnect and retry; completed items will be skipped."}])
        db.commit()


def shutdown_imports():
    if _executor:
        _stop.set()
        _executor.shutdown(wait=False, cancel_futures=True)


def submit_import(job_id: int, connection: Connection):
    if _executor is None:
        raise PiwigoError("The import worker is not available. Restart the server.")
    try:
        _executor.submit(run_import, job_id, connection, _stop)
    except RuntimeError:
        raise PiwigoError("The import worker is not available. Restart the server.")


class ImportStopped(Exception):
    pass


def checkpoint(db, job_id: int, stop: threading.Event) -> PiwigoImportJob:
    job = db.get(PiwigoImportJob, job_id, populate_existing=True)
    if not job or job.cancel_requested or stop.is_set():
        raise ImportStopped()
    user = db.get(User, job.user_id, populate_existing=True)
    if not user or not user.is_active or user.role != "admin":
        raise PiwigoError("Administrator access changed. The import was stopped.")
    if not db.get(Album, job.album_id, populate_existing=True):
        raise PiwigoError("The destination album was removed.")
    return job


def append_error(job, filename, message):
    entries = json.loads(job.errors or "[]")
    if len(entries) < 100:
        entries.append({"file": str(filename)[:255], "error": str(message)[:500]})
    job.errors = json.dumps(entries)


def unique_category_name(db, album_id, parent_id, name):
    candidate, suffix = name, 1
    while db.query(Category.id).filter(Category.album_id == album_id, Category.parent_id == parent_id, Category.name == candidate).first():
        suffix += 1
        ending = f" (Piwigo {suffix})"
        candidate = name[:140-len(ending)] + ending
    return candidate


def import_category(db, job, client, source, parent_id):
    mapping = db.query(PiwigoCategoryMap).filter_by(source_key=client.source_key, album_id=job.album_id, source_category_id=source["id"]).first()
    if mapping:
        category = db.get(Category, mapping.category_id)
        if category and category.album_id == job.album_id:
            return category.id  # Preserve local renames, moves and descriptions.
        db.delete(mapping)
        db.flush()
    category = Category(album_id=job.album_id, parent_id=parent_id, name=unique_category_name(db, job.album_id, parent_id, source["name"]), description=source["description"] or None, sort_order=source["order"], created_by=job.user_id)
    db.add(category)
    db.flush()
    db.add(PiwigoCategoryMap(source_key=client.source_key, album_id=job.album_id, source_category_id=source["id"], category_id=category.id))
    return category.id


def parse_taken_at(value):
    try:
        date = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return date.astimezone(timezone.utc).replace(tzinfo=None) if date.tzinfo else date
    except (ValueError, TypeError):
        return None


def source_people(info):
    """Only explicit person labels exposed by a source/plugin, never guessed tags."""
    rows = info.get("people", [])
    if not isinstance(rows, list):
        return []
    return list(dict.fromkeys(name for row in rows[:100]
                             if isinstance(row, (str, dict))
                             if (name := plain_text(row.get("name") if isinstance(row, dict) else row, 160).strip())))


def source_author(info, client, user_names):
    """Prefer photographer credit; uploader lookup is optional and read-only."""
    author = plain_text(info.get("author"), 255).strip()
    if author:
        return author
    try:
        user_id = int(info.get("added_by"))
        if user_id <= 0:
            return None
    except (TypeError, ValueError):
        return None
    if user_id not in user_names:
        user_names[user_id] = None
        try:
            result = client.api("pwg.users.getList", user_id=user_id, display="username", per_page=1, page=0)
            rows = result_list(result.get("users") if isinstance(result, dict) else result, "user")
            for row in rows:
                if isinstance(row, dict) and str(row.get("id")) == str(user_id):
                    user_names[user_id] = plain_text(row.get("username"), 255).strip() or None
                    break
        except PiwigoError:
            # Reader/guest accounts often cannot inspect users. Keep importing.
            pass
    return user_names[user_id]


def finish_job(job_id, status, error=None):
    with SessionLocal() as db:
        job = db.get(PiwigoImportJob, job_id)
        if not job:
            return
        job.status = status
        job.stage = {"completed": "Import completed", "completed_with_errors": "Import completed with errors", "cancelled": "Import cancelled", "failed": "Import failed"}[status]
        job.current_file = None
        if error:
            append_error(job, "", error)
        if job.notify_users and not job.notified and job.imported:
            user = db.get(User, job.user_id)
            first = db.get(Photo, job.first_photo_id) if job.first_photo_id else None
            if user and user.is_active and db.get(Album, job.album_id):
                notify_upload(db, job.album_id, first.category_id if first else None, user, job.imported, first_photo_id=first.id if first else None, video_count=job.video_count)
            job.notified = True
        db.commit()


def run_import(job_id: int, connection: Connection, stop=None):
    stop = stop or threading.Event()
    client = connection.client
    try:
        with SessionLocal() as db:
            job = checkpoint(db, job_id, stop)
            job.status, job.stage = "running", "Listing Piwigo media"
            db.commit()
            categories = select_categories(client.categories, json.loads(job.category_ids), False)
            work = []
            for category in categories:
                checkpoint(db, job_id, stop)
                for image_id in client.images(category["id"], checkpoint_callback=lambda: checkpoint(db, job_id, stop)):
                    work.append((category["id"], image_id))
                    if len(work) > MAX_ITEMS:
                        raise PiwigoError("This import exceeds 10000 items. Select fewer categories and import in batches.")
            job.items_total, job.stage = len(work), "Creating categories"
            db.commit()
            targets = {}
            for source in categories:
                job = checkpoint(db, job_id, stop)
                targets[source["id"]] = import_category(db, job, client, source, targets.get(source["parent_id"]))
                job.categories_done += 1
                db.commit()
            job.stage = "Importing media"
            db.commit()
            info_cache = {}
            user_names = {}
            for category_id, image_id in work:
                job = checkpoint(db, job_id, stop)
                mapping = db.query(PiwigoMediaMap).filter_by(source_key=client.source_key, album_id=job.album_id, source_category_id=category_id, source_image_id=image_id).first()
                existing = db.get(Photo, mapping.photo_id) if mapping else None
                if existing and existing.source_author:
                    job.skipped += 1
                    db.commit()
                    continue
                if image_id not in info_cache:
                    try:
                        info = client.api("pwg.images.getInfo", image_id=image_id, comments_per_page=0)
                    except PiwigoError:
                        if not existing:
                            raise
                        # Missing attribution is not a reason to fail a completed item.
                        job.skipped += 1
                        db.commit()
                        continue
                    if not isinstance(info, dict) or str(info.get("id")) != str(image_id):
                        raise PiwigoError("Piwigo returned invalid image metadata.")
                    # Do not retain full derivative/comment/category responses for
                    # every image: large galleries must have bounded metadata use.
                    name = Path(str(info.get("file") or f"piwigo-{image_id}.jpg").replace("\\", "/")).name[:255]
                    info_cache[image_id] = {
                        "file": name, "url": str(info.get("element_url") or "")[:8193],
                        "title": plain_text(info.get("name_raw") or info.get("name"), 200) or Path(name).stem[:200],
                        "description": plain_text(info.get("comment_raw") or info.get("comment"), 4000) or None,
                        "tags": ", ".join(plain_text(tag.get("name"), 100).replace(",", " ") for tag in result_list(info.get("tags"), "tag")[:100] if isinstance(tag, dict))[:300] or None,
                        "taken_at": parse_taken_at(str(info.get("date_creation") or "")[:64]),
                        "source_author": source_author(info, client, user_names),
                        "people": source_people(info),
                    }
                info = info_cache[image_id]
                if existing:
                    existing.source_author = info["source_author"]
                    job.skipped += 1
                    db.commit()
                    continue
                job = checkpoint(db, job_id, stop)
                name = info["file"]
                job.current_file = name
                db.commit()
                stored = None
                try:
                    is_video = Path(name).suffix.lower() in VIDEO_FORMATS
                    limit = (settings.max_video_upload_mb if is_video else settings.max_upload_mb) * 1024 * 1024
                    data = client.download(info["url"], limit)
                    checkpoint(db, job_id, stop)
                    stored = (store_video if is_video else store_image)(data, job.album_id, name)
                    job = checkpoint(db, job_id, stop)
                    if not db.get(Category, targets[category_id]):
                        raise PiwigoError("An import category was removed. Reconnect and retry.")
                    taken = info["taken_at"]
                    if taken:
                        stored["taken_at"] = taken
                    photo = Photo(album_id=job.album_id, category_id=targets[category_id], uploaded_by=job.user_id, source_author=info["source_author"], title=info["title"], description=info["description"], tags=info["tags"], **stored)
                    db.add(photo)
                    db.flush()
                    from .faces import import_people_labels
                    import_people_labels(db, photo, info["people"])
                    db.add(PiwigoMediaMap(source_key=client.source_key, album_id=job.album_id, source_category_id=category_id, source_image_id=image_id, photo_id=photo.id))
                    job.imported += 1
                    job.video_count += int(is_video)
                    if job.first_photo_id is None:
                        job.first_photo_id = photo.id
                    db.commit()
                except (ImageError, PiwigoFileError) as error:
                    db.rollback()
                    if stored:
                        delete_photo_files(SimpleNamespace(**stored))
                    job = checkpoint(db, job_id, stop)
                    job.failed += 1
                    append_error(job, name, str(error))
                    db.commit()
                except Exception:
                    db.rollback()
                    if stored:
                        delete_photo_files(SimpleNamespace(**stored))
                    raise
            finish_job(job_id, "completed_with_errors" if job.failed else "completed")
    except ImportStopped:
        finish_job(job_id, "cancelled")
    except PiwigoError as error:
        finish_job(job_id, "failed", str(error))
    except Exception:
        log.error("Piwigo import job %s failed unexpectedly", job_id)
        finish_job(job_id, "failed", "The import stopped unexpectedly. Completed items are kept; reconnect and retry.")
    finally:
        release_connection(connection)
