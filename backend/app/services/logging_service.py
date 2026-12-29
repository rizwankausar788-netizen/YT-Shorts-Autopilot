"""Centralized Hinglish + redacted technical logging."""
from __future__ import annotations

import logging
from sqlalchemy.orm import Session

from app.models import AppLog
from app.security import redact_secrets

logger = logging.getLogger("ytsa")


def record_log(
    db: Session,
    category: str,
    message_hinglish: str,
    *,
    level: str = "INFO",
    detail: str = "",
    run_id: int | None = None,
    clip_id: int | None = None,
    commit: bool = True,
) -> AppLog:
    safe_msg = redact_secrets(message_hinglish)
    safe_detail = redact_secrets(detail)
    entry = AppLog(
        level=level.upper(),
        category=category,
        message_hinglish=safe_msg,
        detail_redacted=safe_detail,
        run_id=run_id,
        clip_id=clip_id,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    log_fn = getattr(logger, level.lower(), logger.info)
    log_fn("[%s] %s %s", category, safe_msg, f"| {safe_detail[:200]}" if safe_detail else "")
    return entry
