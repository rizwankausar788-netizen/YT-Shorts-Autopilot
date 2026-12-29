"""Pipeline Run & Scheduler API routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_admin
from app.models import AdminUser, PipelineRun
from app.services.kaggle_orchestrator import start_kaggle_run, stop_pipeline_run, sync_kaggle_run
from app.services.quota import get_quota_snapshot
from app.services.scheduler import compute_next_run_ist
from app.services.settings_service import get_or_create_app_settings

router = APIRouter(prefix="/api/runs", tags=["runs"])


def serialize_run(row: PipelineRun) -> dict:
    return {
        "id": row.id,
        "trigger_type": row.trigger_type,
        "status": row.status,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "ended_at": row.ended_at.isoformat() if row.ended_at else None,
        "duration_limit_min": row.duration_limit_min,
        "gpu_minutes_used": row.gpu_minutes_used,
        "clips_created": row.clips_created,
        "clips_skipped_resume": row.clips_skipped_resume,
        "kaggle_kernel_slug": row.kaggle_kernel_slug,
        "kaggle_status": row.kaggle_status,
        "summary_hinglish": row.summary_hinglish,
        "error_detail": row.error_detail,
        "is_demo": row.is_demo,
    }


@router.get("")
def list_runs(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    app_settings = get_or_create_app_settings(db)
    rows = db.query(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(30).all()
    return {
        "runs": [serialize_run(r) for r in rows],
        "schedule": compute_next_run_ist(app_settings),
        "quota": get_quota_snapshot(db),
    }


@router.post("/start")
async def trigger_manual_run(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return await start_kaggle_run(db, trigger_type="manual")


@router.get("/{run_id}")
def get_run(
    run_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    row = db.get(PipelineRun, run_id)
    if not row:
        raise HTTPException(status_code=404, detail="Run nahi mila.")
    return {"run": serialize_run(row)}


@router.post("/{run_id}/stop")
def stop_run(
    run_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    row = db.get(PipelineRun, run_id)
    if not row:
        raise HTTPException(status_code=404, detail="Run nahi mila.")
    return stop_pipeline_run(db, row)


@router.post("/{run_id}/sync")
async def sync_run(
    run_id: int,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    row = db.get(PipelineRun, run_id)
    if not row:
        raise HTTPException(status_code=404, detail="Run nahi mila.")
    return await sync_kaggle_run(db, row)
