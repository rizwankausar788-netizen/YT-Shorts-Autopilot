"""Dashboard, Settings, Upload History, Quota, Logs, Demo Mode, and Health routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import compute_base_url, require_admin
from app.models import AdminUser, AppLog, AppSettings, Clip, PipelineRun, SourceItem
from app.routers.clips import serialize_clip
from app.routers.runs import serialize_run
from app.services.connections import list_all_connections
from app.services.demo import clear_demo_data, seed_demo_data
from app.services.quota import get_quota_snapshot
from app.services.scheduler import compute_next_run_ist, reschedule_daily_job
from app.services.settings_service import get_or_create_app_settings

router = APIRouter(prefix="/api", tags=["core"])


class SettingsUpdateRequest(BaseModel):
    daily_run_enabled: bool | None = None
    daily_run_time_ist: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    max_duration_min: int | None = None
    max_shorts_per_day: int | None = Field(default=None, ge=1, le=20)
    weekly_gpu_budget_min: int | None = Field(default=None, ge=60, le=1800)
    caption_style: str | None = None
    clip_min_sec: int | None = Field(default=None, ge=10, le=55)
    clip_max_sec: int | None = Field(default=None, ge=15, le=60)
    language: str | None = None
    upload_mode: str | None = None
    scheduled_publish_time_ist: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    default_ai_disclosure: bool | None = None
    default_made_for_kids: bool | None = None
    drive_input_folder_id: str | None = None
    drive_input_folder_name: str | None = None
    drive_output_folder_id: str | None = None
    drive_output_folder_name: str | None = None
    ai_provider_order: str | None = None
    demo_mode: bool | None = None


def serialize_settings(row: AppSettings) -> dict:
    return {
        "daily_run_enabled": row.daily_run_enabled,
        "daily_run_time_ist": row.daily_run_time_ist,
        "max_duration_min": row.max_duration_min,
        "max_shorts_per_day": row.max_shorts_per_day,
        "weekly_gpu_budget_min": row.weekly_gpu_budget_min,
        "caption_style": row.caption_style,
        "clip_min_sec": row.clip_min_sec,
        "clip_max_sec": row.clip_max_sec,
        "language": row.language,
        "upload_mode": row.upload_mode,
        "scheduled_publish_time_ist": row.scheduled_publish_time_ist,
        "default_ai_disclosure": row.default_ai_disclosure,
        "default_made_for_kids": row.default_made_for_kids,
        "drive_input_folder_id": row.drive_input_folder_id,
        "drive_input_folder_name": row.drive_input_folder_name,
        "drive_output_folder_id": row.drive_output_folder_id,
        "drive_output_folder_name": row.drive_output_folder_name,
        "ai_provider_order": row.ai_provider_order,
        "demo_mode": row.demo_mode,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("/health")
def health_check():
    return {"ok": True, "service": "yt-shorts-autopilot"}


@router.get("/dashboard")
def get_dashboard(
    request: Request,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    app_settings = get_or_create_app_settings(db)
    redirect_uri = f"{compute_base_url(request)}/api/connections/google/callback"
    conns = list_all_connections(db, redirect_uri=redirect_uri)
    quota = get_quota_snapshot(db)
    schedule = compute_next_run_ist(app_settings)

    latest_run = db.query(PipelineRun).order_by(PipelineRun.started_at.desc()).first()
    ready_count = db.query(Clip).filter(Clip.status.in_(["ready", "approved", "quota_paused"])).count()
    waiting_sources = db.query(SourceItem).filter(SourceItem.status == "waiting").count()
    demo_count = db.query(Clip).filter(Clip.is_demo.is_(True)).count()
    uploaded_total = db.query(Clip).filter(Clip.status.in_(["completed", "processing_yt", "uploaded"])).count()

    return {
        "latest_run": serialize_run(latest_run) if latest_run else None,
        "clips_ready": ready_count,
        "sources_waiting": waiting_sources,
        "uploaded_total": uploaded_total,
        "uploaded_today": quota["yt_uploads_used"],
        "demo_items_present": demo_count > 0,
        "demo_mode": app_settings.demo_mode,
        "upload_mode": app_settings.upload_mode,
        "quota": quota,
        "schedule": schedule,
        "connections": conns,
        "settings": serialize_settings(app_settings),
    }


@router.get("/quota")
def get_quota(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return get_quota_snapshot(db)


@router.get("/settings")
def read_settings(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    app_settings = get_or_create_app_settings(db)
    return {
        "settings": serialize_settings(app_settings),
        "schedule": compute_next_run_ist(app_settings),
    }


@router.patch("/settings")
def update_settings(
    body: SettingsUpdateRequest,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    app_settings = get_or_create_app_settings(db)
    updates = body.model_dump(exclude_unset=True)

    if "max_duration_min" in updates:
        val = int(updates["max_duration_min"])
        updates["max_duration_min"] = 120 if val >= 90 else 60

    if "upload_mode" in updates and updates["upload_mode"] not in (
        "private_approve",
        "auto_public",
        "auto_unlisted",
        "scheduled",
    ):
        updates["upload_mode"] = "private_approve"

    if "caption_style" in updates and updates["caption_style"] not in (
        "bold_yellow",
        "clean_white",
        "neon_pop",
    ):
        updates["caption_style"] = "bold_yellow"

    if "language" in updates and updates["language"] not in ("hinglish", "hindi", "english"):
        updates["language"] = "hinglish"

    for k, v in updates.items():
        setattr(app_settings, k, v)

    if app_settings.clip_min_sec >= app_settings.clip_max_sec:
        app_settings.clip_max_sec = min(60, app_settings.clip_min_sec + 15)

    db.commit()
    db.refresh(app_settings)
    reschedule_daily_job(app_settings)
    return {
        "ok": True,
        "settings": serialize_settings(app_settings),
        "schedule": compute_next_run_ist(app_settings),
        "message": "Settings save ho gayi!",
    }


@router.get("/history")
def get_history(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Clip)
        .filter(Clip.status.in_(["completed", "processing_yt", "uploaded", "failed", "quota_paused", "rejected"]))
        .order_by(Clip.updated_at.desc())
        .limit(100)
        .all()
    )
    return {
        "items": [serialize_clip(r) for r in rows],
        "quota": get_quota_snapshot(db),
    }


@router.get("/logs")
def get_logs(
    limit: int = 80,
    category: str | None = None,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(AppLog)
    if category:
        q = q.filter(AppLog.category == category)
    rows = q.order_by(AppLog.created_at.desc()).limit(min(300, max(1, limit))).all()
    return {
        "logs": [
            {
                "id": r.id,
                "level": r.level,
                "category": r.category,
                "message_hinglish": r.message_hinglish,
                "detail_redacted": r.detail_redacted,
                "run_id": r.run_id,
                "clip_id": r.clip_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.delete("/logs")
def clear_logs(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    deleted = db.query(AppLog).delete()
    db.commit()
    return {"ok": True, "deleted": deleted}


@router.post("/demo/seed")
def seed_demo(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    app_settings = get_or_create_app_settings(db)
    app_settings.demo_mode = True
    db.commit()
    res = seed_demo_data(db, force_media=False)
    return {"ok": True, **res, "message": "DEMO sample data load ho gaya!"}


@router.post("/demo/reset")
def reset_demo(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    app_settings = get_or_create_app_settings(db)
    app_settings.demo_mode = False
    db.commit()
    res = clear_demo_data(db)
    return {"ok": True, **res, "message": "DEMO data hata diya gaya. Ab live mode active hai!"}
