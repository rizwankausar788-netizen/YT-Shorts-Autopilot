"""Shared FastAPI dependencies (auth cookies, base URL detection)."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import AdminUser
from app.security import verify_session_token


def get_current_admin(request: Request, db: Session = Depends(get_db)) -> AdminUser | None:
    cfg = get_settings()
    token = request.cookies.get(cfg.cookie_name)
    payload = verify_session_token(token)
    if not payload:
        return None
    uid = payload.get("uid")
    if uid is None:
        return None
    return db.get(AdminUser, int(uid))


def require_admin(admin: AdminUser | None = Depends(get_current_admin)) -> AdminUser:
    if admin is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Pehle login karein — session expire ho gaya hai.",
        )
    return admin


def compute_base_url(request: Request) -> str:
    cfg = get_settings()
    if cfg.public_base_url:
        return cfg.public_base_url
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}".rstrip("/")


def is_https_request(request: Request) -> bool:
    cfg = get_settings()
    if cfg.cookie_secure:
        return True
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").lower()
    return proto == "https"
