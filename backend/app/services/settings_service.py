"""Singleton AppSettings helper."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AppSettings


def get_or_create_app_settings(db: Session) -> AppSettings:
    row = db.get(AppSettings, 1)
    if row is None:
        cfg = get_settings()
        row = AppSettings(
            id=1,
            daily_run_enabled=True,
            daily_run_time_ist="09:00",
            max_duration_min=60,
            max_shorts_per_day=3,
            weekly_gpu_budget_min=cfg.default_weekly_gpu_budget_min,
            caption_style="bold_yellow",
            clip_min_sec=25,
            clip_max_sec=55,
            language="hinglish",
            upload_mode="private_approve",
            scheduled_publish_time_ist="18:00",
            default_ai_disclosure=False,
            default_made_for_kids=False,
            ai_provider_order="groq,gemini,local",
            demo_mode=True,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row
