"""Source Queue routes: paste YouTube URLs, pick from Google Drive Input folder, or upload video file."""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import require_admin
from app.models import AdminUser, SourceItem
from app.services.connections import list_drive_videos_in_folder
from app.services.dedupe import compute_source_hash, extract_youtube_video_id
from app.services.logging_service import record_log
from app.services.settings_service import get_or_create_app_settings

router = APIRouter(prefix="/api/sources", tags=["sources"])


class AddUrlsRequest(BaseModel):
    urls_text: str = Field(..., min_length=1)
    title: str = Field(default="", max_length=250)
    rights_confirmed: bool = False


class AddDriveSourceRequest(BaseModel):
    file_id: str = Field(..., min_length=3, max_length=255)
    title: str = Field(..., min_length=1, max_length=250)
    rights_confirmed: bool = False


def _serialize_source(row: SourceItem) -> dict:
    return {
        "id": row.id,
        "source_type": row.source_type,
        "source_ref": row.source_ref,
        "canonical_hash": row.canonical_hash,
        "title": row.title,
        "status": row.status,
        "rights_confirmed": row.rights_confirmed,
        "retry_count": row.retry_count,
        "error_hinglish": row.error_hinglish,
        "is_demo": row.is_demo,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("")
def list_sources(
    include_demo: bool = True,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(SourceItem)
    if not include_demo:
        q = q.filter(SourceItem.is_demo.is_(False))
    rows = q.order_by(SourceItem.created_at.desc()).all()
    return {"sources": [_serialize_source(r) for r in rows]}


@router.post("/urls")
def add_url_sources(
    body: AddUrlsRequest,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if not body.rights_confirmed:
        raise HTTPException(
            status_code=400,
            detail="Kripya rights checkbox confirm karein: sirf wahi videos add karein jinka right aapke paas hai.",
        )

    raw_lines = [line.strip() for line in body.urls_text.replace(",", "\n").splitlines() if line.strip()]
    added = []
    duplicates = []
    invalid = []

    for url in raw_lines:
        if not (url.startswith("http://") or url.startswith("https://")):
            invalid.append(url)
            continue
        c_hash = compute_source_hash("url", url)
        existing = db.query(SourceItem).filter(SourceItem.canonical_hash == c_hash).first()
        if existing:
            duplicates.append(url)
            continue
        yt_id = extract_youtube_video_id(url)
        label = body.title.strip() if (body.title.strip() and len(raw_lines) == 1) else (f"YouTube Video ({yt_id})" if yt_id else url[:80])
        item = SourceItem(
            source_type="url",
            source_ref=url,
            canonical_hash=c_hash,
            title=label,
            status="waiting",
            rights_confirmed=True,
            is_demo=False,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        added.append(_serialize_source(item))

    if added:
        record_log(db, "queue", f"{len(added)} nayi video URL(s) Source Queue me add hui.")
    return {
        "ok": True,
        "added": added,
        "duplicates": duplicates,
        "invalid": invalid,
        "message": f"{len(added)} add hui"
        + (f", {len(duplicates)} duplicate skip hui" if duplicates else "")
        + (f", {len(invalid)} invalid URL" if invalid else ""),
    }


@router.get("/drive-files")
async def list_drive_input_files(
    folder_id: str | None = None,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    app_settings = get_or_create_app_settings(db)
    target = folder_id or app_settings.drive_input_folder_id
    if not target:
        raise HTTPException(
            status_code=400,
            detail="Google Drive Input folder set nahi hai. Connect Accounts me 'Create Input/Output Folders' dabayein.",
        )
    try:
        files = await list_drive_videos_in_folder(db, target)
        return {"ok": True, "folder_id": target, "files": files}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/drive")
def add_drive_source(
    body: AddDriveSourceRequest,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if not body.rights_confirmed:
        raise HTTPException(status_code=400, detail="Kripya rights confirmation checkbox tick karein.")
    c_hash = compute_source_hash("drive", body.file_id)
    if db.query(SourceItem).filter(SourceItem.canonical_hash == c_hash).first():
        raise HTTPException(status_code=409, detail="Ye Drive video pehle hi queue me hai (duplicate roka gaya).")
    item = SourceItem(
        source_type="drive",
        source_ref=body.file_id,
        canonical_hash=c_hash,
        title=body.title,
        status="waiting",
        rights_confirmed=True,
        is_demo=False,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    record_log(db, "queue", f"Drive video '{item.title}' queue me add hui.")
    return {"ok": True, "source": _serialize_source(item)}


@router.post("/upload")
async def upload_source_file(
    file: UploadFile = File(...),
    rights_confirmed: bool = Form(False),
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if not rights_confirmed:
        raise HTTPException(status_code=400, detail="Kripya rights confirmation checkbox tick karein.")
    cfg = get_settings()
    orig_name = Path(file.filename or "upload.mp4").name
    ext = Path(orig_name).suffix.lower() or ".mp4"
    if ext not in (".mp4", ".mov", ".mkv", ".webm", ".avi"):
        raise HTTPException(status_code=400, detail="Sirf video files allowed hain (.mp4, .mov, .mkv, .webm).")

    temp_path = cfg.uploads_dir / f"tmp_{orig_name}"
    sha = hashlib.sha256()
    total = 0
    max_bytes = cfg.max_upload_file_mb * 1024 * 1024
    with open(temp_path, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            total += len(chunk)
            if total > max_bytes:
                out.close()
                temp_path.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail=f"File limit ({cfg.max_upload_file_mb} MB) se badi hai.")
            sha.update(chunk)
            out.write(chunk)

    file_hash = sha.hexdigest()
    c_hash = compute_source_hash("upload", file_hash)
    if db.query(SourceItem).filter(SourceItem.canonical_hash == c_hash).first():
        temp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail="Ye exact video file pehle hi upload/queue ho chuki hai (duplicate roka gaya).")

    final_path = cfg.uploads_dir / f"{file_hash[:16]}{ext}"
    shutil.move(str(temp_path), str(final_path))
    item = SourceItem(
        source_type="upload",
        source_ref=str(final_path),
        canonical_hash=c_hash,
        title=orig_name,
        status="waiting",
        rights_confirmed=True,
        is_demo=False,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    record_log(db, "queue", f"Video file '{orig_name}' upload aur queue ho gayi.")
    return {"ok": True, "source": _serialize_source(item)}


@router.post("/{source_id}/retry")
def retry_source(
    source_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    row = db.get(SourceItem, source_id)
    if not row:
        raise HTTPException(status_code=404, detail="Source nahi mila.")
    row.status = "waiting"
    row.retry_count += 1
    row.error_hinglish = ""
    db.commit()
    db.refresh(row)
    record_log(db, "queue", f"Source '{row.title}' retry ke liye queue me waapas daal diya gaya.")
    return {"ok": True, "source": _serialize_source(row)}


@router.delete("/{source_id}")
def delete_source(
    source_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    row = db.get(SourceItem, source_id)
    if not row:
        raise HTTPException(status_code=404, detail="Source nahi mila.")
    title = row.title
    if row.source_type == "upload" and row.source_ref and Path(row.source_ref).exists():
        try:
            Path(row.source_ref).unlink()
        except OSError:
            pass
    db.delete(row)
    db.commit()
    record_log(db, "queue", f"Source '{title}' queue se hata diya gaya.")
    return {"ok": True}
