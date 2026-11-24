from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_admin
from ..models import Album, PiwigoImportJob, User
from ..piwigo_client import PiwigoClient, PiwigoError
from ..piwigo_import import ACTIVE, START_LOCK, claim_connection, release_connection, remember_connection, select_categories, submit_import

router = APIRouter(prefix="/imports/piwigo", tags=["piwigo-import"])


class ConnectIn(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    username: str = Field(default="", max_length=200)
    password: SecretStr = SecretStr("")


class ImportIn(BaseModel):
    connection_id: str = Field(min_length=20, max_length=100)
    album_id: int = Field(gt=0)
    category_ids: list[Annotated[int, Field(gt=0, le=2147483647)]] = Field(min_length=1, max_length=500)
    include_children: bool = True
    notify_users: bool = True


def job_out(job):
    return {name: getattr(job, name) for name in (
        "id", "album_id", "source_url", "status", "stage", "categories_total", "categories_done", "items_total",
        "imported", "skipped", "failed", "current_file", "cancel_requested", "created_at",
    )} | {"errors": json.loads(job.errors or "[]")}


@router.post("/connect")
def connect(payload: ConnectIn, admin: User = Depends(require_admin)):
    try:
        client = PiwigoClient(payload.url)
        rows = client.connect(payload.username, payload.password.get_secret_value())
        ordered = select_categories(rows, [item["id"] for item in rows], False) if rows else []
        identifier = remember_connection(admin.id, client)
        return {"connection_id": identifier, "source_url": client.base_url, "categories": ordered}
    except PiwigoError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/jobs")
def jobs(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [job_out(job) for job in db.query(PiwigoImportJob).filter(PiwigoImportJob.user_id == admin.id).order_by(PiwigoImportJob.id.desc()).limit(20)]


@router.post("/jobs", status_code=202)
def start(payload: ImportIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    with START_LOCK:
        return start_job(payload, admin, db)


def start_job(payload, admin, db):
    if not db.get(Album, payload.album_id):
        raise HTTPException(status_code=404, detail="The destination album does not exist.")
    if db.query(PiwigoImportJob.id).filter(PiwigoImportJob.user_id == admin.id, PiwigoImportJob.status.in_(ACTIVE)).first():
        raise HTTPException(status_code=409, detail="An import is already running. Open its progress before starting another.")
    if db.query(PiwigoImportJob.id).filter(PiwigoImportJob.status.in_(ACTIVE)).count() >= 5:
        raise HTTPException(status_code=409, detail="The import queue is full. Try again after an existing import finishes.")
    connection = None
    job = None
    try:
        connection = claim_connection(payload.connection_id, admin.id)
        selected = select_categories(connection.client.categories, payload.category_ids, payload.include_children)
        job = PiwigoImportJob(user_id=admin.id, album_id=payload.album_id, source_url=connection.client.base_url,
                              category_ids=json.dumps([item["id"] for item in selected]), categories_total=len(selected), notify_users=payload.notify_users)
        db.add(job)
        db.commit()
        submit_import(job.id, connection)
        return job_out(job)
    except PiwigoError as error:
        db.rollback()
        if job is not None and job.id:
            job.status, job.stage = "failed", "Import failed"
            job.errors = json.dumps([{"file": "", "error": str(error)}])
            db.commit()
        if connection:
            release_connection(connection)
        raise HTTPException(status_code=400, detail=str(error))
    except Exception:
        db.rollback()
        if connection:
            release_connection(connection)
        raise


def own_job(db, identifier, admin):
    job = db.query(PiwigoImportJob).filter(PiwigoImportJob.id == identifier, PiwigoImportJob.user_id == admin.id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Import job not found.")
    return job


@router.get("/jobs/{identifier}")
def status(identifier: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return job_out(own_job(db, identifier, admin))


@router.post("/jobs/{identifier}/cancel")
def cancel(identifier: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    job = own_job(db, identifier, admin)
    if job.status in ACTIVE:
        job.cancel_requested = True
        db.commit()
    return job_out(job)
