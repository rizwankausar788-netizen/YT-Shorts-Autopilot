"""Application configuration.

Zero-config locally: automatically creates ./data/ and generates a local
Fernet encryption key on first boot. All environment variables are optional
overrides for cloud deployments (Render / Railway / VPS).
"""
from __future__ import annotations

import os
from pathlib import Path
from functools import lru_cache

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data"


class Settings:
    def __init__(self) -> None:
        self.app_name: str = "YT Shorts Autopilot"
        self.data_dir: Path = Path(os.getenv("DATA_DIR", str(DEFAULT_DATA_DIR))).resolve()
        self.uploads_dir: Path = self.data_dir / "uploads"
        self.clips_dir: Path = self.data_dir / "clips"
        self.demo_media_dir: Path = self.data_dir / "demo_media"
        self.kaggle_stage_dir: Path = self.data_dir / "kaggle_stage"
        self.master_key_file: Path = self.data_dir / ".master.key"
        self.session_secret_file: Path = self.data_dir / ".session.key"

        default_sqlite = f"sqlite:///{(self.data_dir / 'autopilot.db').as_posix()}"
        raw_db_url = os.getenv("DATABASE_URL", default_sqlite).strip()
        # Normalize legacy postgres:// URLs for SQLAlchemy 2.0
        if raw_db_url.startswith("postgres://"):
            raw_db_url = raw_db_url.replace("postgres://", "postgresql://", 1)
        self.database_url: str = raw_db_url

        self.master_encryption_key: str | None = os.getenv("MASTER_ENCRYPTION_KEY") or None
        self.session_secret_env: str | None = os.getenv("SESSION_SECRET") or None
        self.admin_username_env: str | None = os.getenv("ADMIN_USERNAME") or None
        self.admin_password_env: str | None = os.getenv("ADMIN_PASSWORD") or None

        self.public_base_url: str = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
        self.cookie_secure: bool = os.getenv("COOKIE_SECURE", "auto").lower() == "true"
        self.cookie_name: str = "ytsa_session"
        self.session_ttl_seconds: int = int(os.getenv("SESSION_TTL_SECONDS", str(60 * 60 * 24 * 14)))
        self.disable_scheduler: bool = os.getenv("DISABLE_SCHEDULER", "false").lower() == "true"

        self.frontend_dist_dir: Path = REPO_ROOT / "frontend" / "dist"
        self.kaggle_engine_dir: Path = REPO_ROOT / "kaggle_engine"

        # Current defaults (late 2026)
        self.default_groq_model: str = "openai/gpt-oss-120b"
        self.default_gemini_model: str = "gemini-3.5-flash-lite"
        self.default_yt_upload_limit: int = 100
        self.default_weekly_gpu_budget_min: int = 840  # 14 hrs/week (safe under ~30 hrs/week)
        self.max_upload_file_mb: int = int(os.getenv("MAX_UPLOAD_FILE_MB", "500"))

        self.ensure_dirs()

    def ensure_dirs(self) -> None:
        for path in (
            self.data_dir,
            self.uploads_dir,
            self.clips_dir,
            self.demo_media_dir,
            self.kaggle_stage_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """Useful in pytest when overriding env vars."""
    get_settings.cache_clear()
