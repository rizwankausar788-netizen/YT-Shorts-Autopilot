"""SQLAlchemy ORM models for YT Shorts Autopilot."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AdminUser(Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    salt: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Connection(Base):
    __tablename__ = "connections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    encrypted_payload: Mapped[str] = mapped_column(Text, default="", nullable=False)
    masked_summary: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="disconnected", nullable=False)
    account_label: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    avatar_url: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    selected_model: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    extra_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_hinglish: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AppSettings(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    daily_run_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    daily_run_time_ist: Mapped[str] = mapped_column(String(10), default="09:00", nullable=False)
    max_duration_min: Mapped[int] = mapped_column(Integer, default=60, nullable=False)  # 60 or 120
    max_shorts_per_day: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    weekly_gpu_budget_min: Mapped[int] = mapped_column(Integer, default=840, nullable=False)
    caption_style: Mapped[str] = mapped_column(String(40), default="bold_yellow", nullable=False)
    clip_min_sec: Mapped[int] = mapped_column(Integer, default=25, nullable=False)
    clip_max_sec: Mapped[int] = mapped_column(Integer, default=55, nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="hinglish", nullable=False)
    # Upload modes: private_approve (default), auto_public, auto_unlisted, scheduled
    upload_mode: Mapped[str] = mapped_column(String(30), default="private_approve", nullable=False)
    scheduled_publish_time_ist: Mapped[str] = mapped_column(String(10), default="18:00", nullable=False)
    default_ai_disclosure: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_made_for_kids: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    drive_input_folder_id: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    drive_input_folder_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    drive_output_folder_id: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    drive_output_folder_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    ai_provider_order: Mapped[str] = mapped_column(String(100), default="groq,gemini,local", nullable=False)
    demo_mode: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SourceItem(Base):
    __tablename__ = "source_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)  # url / drive / upload
    source_ref: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="waiting", nullable=False)
    rights_confirmed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    checkpoint_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    error_hinglish: Mapped[str] = mapped_column(Text, default="", nullable=False)
    error_detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trigger_type: Mapped[str] = mapped_column(String(20), default="manual", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="queued", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_limit_min: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    gpu_minutes_used: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    clips_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    clips_skipped_resume: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    kaggle_kernel_slug: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    kaggle_status: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    checkpoint_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    summary_hinglish: Mapped[str] = mapped_column(Text, default="", nullable=False)
    error_detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Clip(Base):
    __tablename__ = "clips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("source_items.id", ondelete="SET NULL"), nullable=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("pipeline_runs.id", ondelete="SET NULL"), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hashtags_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    pinned_comment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hook_text: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    start_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    end_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    viral_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    video_path: Mapped[str] = mapped_column(Text, default="", nullable=False)
    thumbnail_path: Mapped[str] = mapped_column(Text, default="", nullable=False)
    drive_video_id: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    drive_thumb_id: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    drive_meta_id: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    ai_disclosure: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    made_for_kids: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="ready", nullable=False, index=True)
    upload_mode_used: Mapped[str] = mapped_column(String(30), default="", nullable=False)
    scheduled_publish_at: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    youtube_video_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    youtube_url: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    thumbnail_applied: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    thumbnail_warning: Mapped[str] = mapped_column(Text, default="", nullable=False)
    upload_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_hinglish: Mapped[str] = mapped_column(Text, default="", nullable=False)
    error_detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class QuotaLedger(Base):
    __tablename__ = "quota_ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bucket_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    metric: Mapped[str] = mapped_column(String(40), nullable=False)
    value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    limit_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AppLog(Base):
    __tablename__ = "app_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    level: Mapped[str] = mapped_column(String(20), default="INFO", nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="app", nullable=False, index=True)
    message_hinglish: Mapped[str] = mapped_column(Text, nullable=False)
    detail_redacted: Mapped[str] = mapped_column(Text, default="", nullable=False)
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clip_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class OAuthState(Base):
    __tablename__ = "oauth_states"

    state: Mapped[str] = mapped_column(String(128), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    redirect_uri: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
