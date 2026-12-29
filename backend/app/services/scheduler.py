"""APScheduler daily run scheduler (Asia/Kolkata) and background upload/thumbnail poller."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.config import get_settings
from app.database import get_session_factory
from app.models import AppSettings, Clip, PipelineRun
from app.services.kaggle_orchestrator import start_kaggle_run, sync_kaggle_run
from app.services.settings_service import get_or_create_app_settings
from app.services.youtube import poll_and_apply_thumbnail, upload_clip_to_youtube

IST = ZoneInfo("Asia/Kolkata")
logger = logging.getLogger("ytsa.scheduler")

_scheduler: AsyncIOScheduler | None = None
_DAILY_JOB_ID = "daily_autopilot_run"
_POLL_JOB_ID = "background_poller"


def parse_hhmm(time_str: str) -> tuple[int, int]:
    try:
        parts = time_str.strip().split(":")
        hh = max(0, min(23, int(parts[0])))
        mm = max(0, min(59, int(parts[1])))
        return hh, mm
    except Exception:
        return 9, 0


def compute_next_run_ist(settings: AppSettings, now_utc: datetime | None = None) -> dict:
    """Pure helper calculating the next scheduled daily run in IST."""
    if not settings.daily_run_enabled:
        return {"enabled": False, "next_run_ist": None, "next_run_label": "Schedule Band Hai (Paused)"}

    now_ist = (now_utc or datetime.now(timezone.utc)).astimezone(IST)
    hh, mm = parse_hhmm(settings.daily_run_time_ist)
    candidate = now_ist.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if candidate <= now_ist:
        candidate += timedelta(days=1)

    is_today = candidate.date() == now_ist.date()
    day_word = "Aaj" if is_today else "Kal"
    return {
        "enabled": True,
        "next_run_ist": candidate.isoformat(),
        "next_run_label": f"{day_word}, {candidate.strftime('%I:%M %p')} IST",
    }


async def _daily_run_job() -> None:
    db = get_session_factory()()
    try:
        app_settings = get_or_create_app_settings(db)
        if not app_settings.daily_run_enabled:
            return
        await start_kaggle_run(db, trigger_type="scheduled")
    except Exception as exc:
        logger.exception("Scheduled daily run error: %s", exc)
    finally:
        db.close()


async def _background_poll_job() -> None:
    db = get_session_factory()()
    try:
        # 1. Poll active non-demo Kaggle runs
        active_runs = (
            db.query(PipelineRun)
            .filter(PipelineRun.is_demo.is_(False), PipelineRun.status == "running")
            .all()
        )
        for run in active_runs:
            try:
                await sync_kaggle_run(db, run)
            except Exception as exc:
                logger.warning("Kaggle sync error for run %s: %s", run.id, exc)

        # 2. Poll YouTube processing videos to apply custom thumbnail AFTER processing succeeds
        proc_clips = (
            db.query(Clip)
            .filter(Clip.is_demo.is_(False), Clip.status == "processing_yt")
            .limit(10)
            .all()
        )
        for clip in proc_clips:
            try:
                await poll_and_apply_thumbnail(db, clip)
            except Exception as exc:
                logger.warning("YT poll error for clip %s: %s", clip.id, exc)

        # 3. Retry failed uploads whose backoff elapsed
        now = datetime.now(timezone.utc)
        retry_clips = (
            db.query(Clip)
            .filter(
                Clip.is_demo.is_(False),
                Clip.status == "failed",
                Clip.upload_attempts < 3,
                Clip.next_retry_at.is_not(None),
                Clip.next_retry_at <= now,
            )
            .limit(5)
            .all()
        )
        for clip in retry_clips:
            try:
                await upload_clip_to_youtube(db, clip)
            except Exception as exc:
                logger.warning("Retry upload error for clip %s: %s", clip.id, exc)
    finally:
        db.close()


def reschedule_daily_job(settings: AppSettings) -> None:
    global _scheduler
    if _scheduler is None:
        return
    if _scheduler.get_job(_DAILY_JOB_ID):
        _scheduler.remove_job(_DAILY_JOB_ID)
    if not settings.daily_run_enabled:
        return
    hh, mm = parse_hhmm(settings.daily_run_time_ist)
    _scheduler.add_job(
        _daily_run_job,
        CronTrigger(hour=hh, minute=mm, timezone=IST),
        id=_DAILY_JOB_ID,
        replace_existing=True,
        misfire_grace_time=600,
    )


def start_scheduler() -> None:
    global _scheduler
    if get_settings().disable_scheduler:
        return
    if _scheduler is not None and _scheduler.running:
        return
    _scheduler = AsyncIOScheduler(timezone=IST)
    _scheduler.add_job(
        _background_poll_job,
        IntervalTrigger(minutes=2),
        id=_POLL_JOB_ID,
        replace_existing=True,
    )
    db = get_session_factory()()
    try:
        app_settings = get_or_create_app_settings(db)
        reschedule_daily_job(app_settings)
    finally:
        db.close()
    _scheduler.start()


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None
