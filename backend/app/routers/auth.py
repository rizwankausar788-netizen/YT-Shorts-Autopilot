"""Admin authentication routes (first-time in-app setup, login, logout, password change)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_admin, is_https_request, require_admin
from app.models import AdminUser
from app.security import create_session_token, hash_password, verify_password
from app.services.logging_service import record_log

router = APIRouter(prefix="/api/auth", tags=["auth"])


class AuthCredentials(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    password: str = Field(..., min_length=6, max_length=128)


class LoginCredentials(BaseModel):
    username: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6, max_length=128)


def _set_session_cookie(response: Response, request: Request, user: AdminUser) -> None:
    cfg = get_settings()
    token = create_session_token(user.id, user.username)
    response.set_cookie(
        key=cfg.cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
        max_age=cfg.session_ttl_seconds,
        path="/",
    )


@router.get("/status")
def auth_status(
    admin: AdminUser | None = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    total_users = db.query(AdminUser).count()
    return {
        "needs_setup": total_users == 0,
        "authenticated": admin is not None,
        "username": admin.username if admin else None,
    }


@router.post("/setup")
def setup_admin(
    body: AuthCredentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    if db.query(AdminUser).count() > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin account pehle hi ban chuka hai. Kripya login karein.",
        )
    pw_hash, salt = hash_password(body.password)
    user = AdminUser(username=body.username.strip().lower(), password_hash=pw_hash, salt=salt)
    db.add(user)
    db.commit()
    db.refresh(user)
    _set_session_cookie(response, request, user)
    record_log(db, "auth", f"Admin account '{user.username}' create ho gaya.")
    return {"ok": True, "username": user.username}


@router.post("/login")
def login_admin(
    body: LoginCredentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    uname = body.username.strip().lower()
    user = db.query(AdminUser).filter(AdminUser.username == uname).first()
    if not user or not verify_password(body.password, user.password_hash, user.salt):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username ya password galat hai. Dubara check karein.",
        )
    _set_session_cookie(response, request, user)
    record_log(db, "auth", f"Admin '{user.username}' login hua.")
    return {"ok": True, "username": user.username}


@router.post("/logout")
def logout_admin(response: Response):
    cfg = get_settings()
    response.delete_cookie(key=cfg.cookie_name, path="/")
    return {"ok": True}


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest,
    admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if not verify_password(body.current_password, admin.password_hash, admin.salt):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Purana password galat hai.",
        )
    pw_hash, salt = hash_password(body.new_password)
    admin.password_hash = pw_hash
    admin.salt = salt
    db.commit()
    record_log(db, "auth", "Admin password safely update ho gaya.")
    return {"ok": True, "message": "Password update ho gaya!"}
