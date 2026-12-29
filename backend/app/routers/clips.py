"""Ready Clips, editing metadata, approve/reject, YouTube upload trigger, and media streaming routes."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_admin
from app.models import AdminUser, Clip
from app.services.logging_service import record_log
from app.services.youtube import poll_and_apply_thumbnail, upload_clip_to_youtube

router = APIRouter(prefix="/api/clips", tags=["clips"])


class ClipUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = None
    hashtags: list[str] | None = None
    pinned_comment: str | None = None
    hook_text: str | None = Field(default=None, max_length=160)
    ai_disclosure: bool | None = None
    made_for_kids: bool | None = None


def serialize_clip(row: Clip) -> dict:
    try:
        hashtags = json.loads(row.hashtags_json or "[]")
    except Exception:
        hashtags = []
    return {
        "id": row.id,
        "source_id": row.source_id,
        "run_id": row.run_id,
        "content_hash": row.content_hash,
        "title": row.title,
        "description": row.description,
        "hashtags": hashtags,
        "pinned_comment": row.pinned_comment,
        "hook_text": row.hook_text,
        "start_sec": row.start_sec,
        "end_sec": row.end_sec,
        "duration_sec": row.duration_sec,
        "viral_score": row.viral_score,
        "score_reason": row.score_reason,
        "has_video": bool(row.video_path and Path(row.video_path).exists()),
        "has_thumbnail": bool(row.thumbnail_path and Path(row.thumbnail_path).exists()),
        "video_url": f"/api/clips/{row.id}/media/video" if row.video_path else "",
        "thumbnail_url": f"/api/clips/{row.id}/media/thumb" if row.thumbnail_path else "",
        "drive_video_id": row.drive_video_id,
        "ai_disclosure": row.ai_disclosure,
        "made_for_kids": row.made_for_kids,
        "status": row.status,
        "upload_mode_used": row.upload_mode_used,
        "scheduled_publish_at": row.scheduled_publish_at,
        "youtube_video_id": row.youtube_video_id,
        "youtube_url": row.youtube_url,
        "thumbnail_applied": row.thumbnail_applied,
        "thumbnail_warning": row.thumbnail_warning,
        "upload_attempts": row.upload_attempts,
        "error_hinglish": row.error_hinglish,
        "is_demo": row.is_demo,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("")
def list_clips(
    status_filter: str | None = None,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Clip)
    if status_filter == "ready_queue":
        q = q.filter(Clip.status.in_(["ready", "approved", "failed", "quota_paused", "uploading"]))
    elif status_filter == "history":
        q = q.filter(Clip.status.in_(["processing_yt", "completed", "uploaded"]))
    elif status_filter:
        q = q.filter(Clip.status == status_filter)
    rows = q.order_by(Clip.created_at.desc()).all()
    return {"clips": [serialize_clip(r) for r in rows]}


@router.patch("/{clip_id}")
def update_clip(
    clip_id: int,
    body: ClipUpdateRequest,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip nahi mila.")
    if body.title is not None:
        clip.title = body.title.strip()
    if body.description is not None:
        clip.description = body.description
    if body.hashtags is not None:
        clip.hashtags_json = json.dumps([t if t.startswith("#") else f"#{t}" for t in body.hashtags if t.strip()])
    if body.pinned_comment is not None:
        clip.pinned_comment = body.pinned_comment
    if body.hook_text is not None:
        clip.hook_text = body.hook_text.strip()
    if body.ai_disclosure is not None:
        clip.ai_disclosure = body.ai_disclosure
    if body.made_for_kids is not None:
        clip.made_for_kids = body.made_for_kids
    db.commit()
    db.refresh(clip)
    return {"ok": True, "clip": serialize_clip(clip)}


@router.post("/{clip_id}/approve")
async def approve_and_upload_clip(
    clip_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip nahi mila.")
    if clip.is_demo:
        raise HTTPException(
            status_code=403,
            detail="DEMO clip kabhi YouTube par upload nahi ho sakta. Real account connect karke apni video process karein.",
        )
    clip.status = "approved"
    db.commit()
    res = await upload_clip_to_youtube(db, clip)
    db.refresh(clip)
    return {**res, "clip": serialize_clip(clip)}


@router.post("/{clip_id}/reject")
def reject_clip(
    clip_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip nahi mila.")
    clip.status = "rejected"
    db.commit()
    db.refresh(clip)
    record_log(db, "pipeline", f"Clip '{clip.title[:40]}' reject kar diya gaya.", clip_id=clip.id)
    return {"ok": True, "clip": serialize_clip(clip)}


@router.post("/{clip_id}/retry-upload")
async def retry_upload_clip(
    clip_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip nahi mila.")
    if clip.is_demo:
        raise HTTPException(status_code=403, detail="DEMO clip upload nahi ho sakta.")
    res = await upload_clip_to_youtube(db, clip)
    db.refresh(clip)
    return {**res, "clip": serialize_clip(clip)}


@router.post("/{clip_id}/poll-thumbnail")
async def poll_clip_thumbnail(
    clip_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip nahi mila.")
    res = await poll_and_apply_thumbnail(db, clip)
    db.refresh(clip)
    return {**res, "clip": serialize_clip(clip)}


@router.get("/{clip_id}/media/thumb")
def get_clip_thumbnail(
    clip_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    clip = db.get(Clip, clip_id)
    if not clip or not clip.thumbnail_path or not Path(clip.thumbnail_path).exists():
        raise HTTPException(status_code=404, detail="Thumbnail nahi mila.")
    media_type = "image/jpeg" if clip.thumbnail_path.lower().endswith((".jpg", ".jpeg")) else "image/png"
    return FileResponse(clip.thumbnail_path, media_type=media_type)


@router.get("/{clip_id}/media/video")
def get_clip_video(
    clip_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    clip = db.get(Clip, clip_id)
    if not clip or not clip.video_path or not Path(clip.video_path).exists():
        raise HTTPException(status_code=404, detail="Video preview nahi mila.")
    return FileResponse(clip.video_path, media_type="video/mp4")
