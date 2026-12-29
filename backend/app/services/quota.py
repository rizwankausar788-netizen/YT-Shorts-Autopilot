"""Quota ledger & guards for Kaggle weekly GPU budget and YouTube daily uploads."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import QuotaLedger
from app.services.settings_service import get_or_create_app_settings

IST = ZoneInfo("Asia/Kolkata")
PT = ZoneInfo("America/Los_Angeles")


def get_gpu_week_bucket(now_utc: datetime | None = None) -> str:
    now = (now_utc or datetime.now(timezone.utc)).astimezone(IST)
    iso_year, iso_week, _ = now.isocalendar()
    return f"gpu_week:{iso_year}-W{iso_week:02d}"


def get_yt_day_bucket(now_utc: datetime | None = None) -> str:
    # YouTube Data API resets daily quotas at midnight Pacific Time
    now = (now_utc or datetime.now(timezone.utc)).astimezone(PT)
    return f"yt_day_pt:{now.strftime('%Y-%m-%d')}"


def get_yt_units_bucket(now_utc: datetime | None = None) -> str:
    now = (now_utc or datetime.now(timezone.utc)).astimezone(PT)
    return f"yt_units_pt:{now.strftime('%Y-%m-%d')}"


def _get_or_create_bucket(db: Session, bucket_key: str, metric: str, limit_value: float) -> QuotaLedger:
    row = db.query(QuotaLedger).filter(QuotaLedger.bucket_key == bucket_key).first()
    if row is None:
        row = QuotaLedger(bucket_key=bucket_key, metric=metric, value=0.0, limit_value=limit_value)
        db.add(row)
        db.commit()
        db.refresh(row)
    elif row.limit_value != limit_value:
        row.limit_value = limit_value
        db.commit()
        db.refresh(row)
    return row


def get_quota_snapshot(db: Session, now_utc: datetime | None = None) -> dict:
    app_settings = get_or_create_app_settings(db)
    cfg = get_settings()

    gpu_bucket = _get_or_create_bucket(
        db, get_gpu_week_bucket(now_utc), "gpu_minutes", float(app_settings.weekly_gpu_budget_min)
    )
    yt_bucket = _get_or_create_bucket(
        db, get_yt_day_bucket(now_utc), "yt_uploads", float(cfg.default_yt_upload_limit)
    )
    yt_units_bucket = _get_or_create_bucket(
        db, get_yt_units_bucket(now_utc), "yt_api_units", 10000.0
    )

    gpu_used = round(gpu_bucket.value, 1)
    gpu_limit = int(app_settings.weekly_gpu_budget_min)
    gpu_remaining = max(0.0, round(gpu_limit - gpu_used, 1))
    gpu_pct = min(100.0, round((gpu_used / gpu_limit) * 100, 1)) if gpu_limit > 0 else 100.0

    yt_used = int(yt_bucket.value)
    yt_limit = int(cfg.default_yt_upload_limit)
    yt_remaining = max(0, yt_limit - yt_used)

    return {
        "gpu_week_bucket": gpu_bucket.bucket_key,
        "gpu_minutes_used": gpu_used,
        "gpu_minutes_limit": gpu_limit,
        "gpu_minutes_remaining": gpu_remaining,
        "gpu_percent": gpu_pct,
        "kaggle_free_estimate_min": 1800,  # ~30 GPU hours/week free reference
        "gpu_warning": gpu_pct >= 80.0,
        "gpu_exhausted": gpu_remaining < 1,
        "yt_day_bucket": yt_bucket.bucket_key,
        "yt_uploads_used": yt_used,
        "yt_uploads_limit": yt_limit,
        "yt_uploads_remaining": yt_remaining,
        "yt_units_used": int(yt_units_bucket.value),
        "yt_units_limit": 10000,
    }


def check_gpu_budget(db: Session, requested_duration_min: int, now_utc: datetime | None = None) -> tuple[bool, str, dict]:
    snap = get_quota_snapshot(db, now_utc)
    if snap["gpu_minutes_used"] + requested_duration_min > snap["gpu_minutes_limit"]:
        msg = (
            f"Weekly GPU limit cross ho jaayegi ({snap['gpu_minutes_used']:.0f} + {requested_duration_min} "
            f"> {snap['gpu_minutes_limit']} min). Run roka gaya hai — Schedule settings me budget check karein ya agle hafte wait karein."
        )
        return False, msg, snap
    if snap["gpu_warning"]:
        msg = (
            f"Dhyan dein: aapne is hafte ka {snap['gpu_percent']:.0f}% GPU budget use kar liya hai "
            f"({snap['gpu_minutes_used']:.0f}/{snap['gpu_minutes_limit']} min)."
        )
        return True, msg, snap
    return True, "", snap


def add_gpu_minutes(db: Session, minutes: float, now_utc: datetime | None = None) -> float:
    app_settings = get_or_create_app_settings(db)
    row = _get_or_create_bucket(
        db, get_gpu_week_bucket(now_utc), "gpu_minutes", float(app_settings.weekly_gpu_budget_min)
    )
    row.value = max(0.0, row.value + max(0.0, minutes))
    db.commit()
    db.refresh(row)
    return row.value


def check_yt_upload_quota(db: Session, now_utc: datetime | None = None) -> tuple[bool, str, dict]:
    snap = get_quota_snapshot(db, now_utc)
    if snap["yt_uploads_used"] >= snap["yt_uploads_limit"]:
        return (
            False,
            f"Aaj ka YouTube upload limit ({snap['yt_uploads_limit']}/day) poora ho gaya. "
            "Quota Pacific Time raat 12 baje reset hoga — baki clips tab tak queue me safe hain.",
            snap,
        )
    return True, "", snap


def record_yt_upload_usage(db: Session, uploads: int = 1, units: int = 1, now_utc: datetime | None = None) -> None:
    cfg = get_settings()
    up_row = _get_or_create_bucket(db, get_yt_day_bucket(now_utc), "yt_uploads", float(cfg.default_yt_upload_limit))
    up_row.value += uploads
    u_row = _get_or_create_bucket(db, get_yt_units_bucket(now_utc), "yt_api_units", 10000.0)
    u_row.value += units
    db.commit()
