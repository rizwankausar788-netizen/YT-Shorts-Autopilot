"""Setup Wizard / Connect Accounts routes (masked secrets only in every response)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import compute_base_url, require_admin
from app.models import AdminUser
from app.services.connections import (
    DEFAULT_GEMINI_MODELS,
    DEFAULT_GROQ_MODELS,
    build_google_authorize_url,
    complete_google_oauth_callback,
    delete_connection,
    ensure_drive_autopilot_folders,
    list_all_connections,
    list_drive_folders,
    parse_kaggle_json_bytes,
    save_gemini_credentials,
    save_google_oauth_client,
    save_groq_credentials,
    save_kaggle_credentials,
    test_gemini_connection,
    test_google_connection,
    test_kaggle_connection,
    test_groq_connection,
)
from app.services.settings_service import get_or_create_app_settings

router = APIRouter(prefix="/api/connections", tags=["connections"])


class KaggleSaveRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=120)
    token: str = Field(..., min_length=1, max_length=400)


class GoogleClientRequest(BaseModel):
    client_id: str = Field(..., min_length=5, max_length=300)
    client_secret: str = Field(default="", max_length=300)


class AiKeySaveRequest(BaseModel):
    api_key: str = Field(default="", max_length=400)
    model: str | None = Field(default=None, max_length=120)


def _google_redirect_uri(request: Request) -> str:
    return f"{compute_base_url(request)}/api/connections/google/callback"


@router.get("")
def get_connections(
    request: Request,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    redirect_uri = _google_redirect_uri(request)
    return {
        "connections": list_all_connections(db, redirect_uri=redirect_uri),
        "redirect_uri": redirect_uri,
        "default_groq_models": DEFAULT_GROQ_MODELS,
        "default_gemini_models": DEFAULT_GEMINI_MODELS,
    }


# --- Kaggle ---
@router.post("/kaggle")
def save_kaggle(
    body: KaggleSaveRequest,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        conn = save_kaggle_credentials(db, body.username, body.token)
        return {"ok": True, "connection": conn, "message": "Kaggle credentials encrypted & saved! Ab Test Connection dabayein."}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/kaggle/upload-json")
async def upload_kaggle_json(
    file: UploadFile = File(...),
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    if len(raw) > 100_000:
        raise HTTPException(status_code=400, detail="File bahut badi hai — sirf kaggle.json upload karein.")
    try:
        username, key = parse_kaggle_json_bytes(raw)
        conn = save_kaggle_credentials(db, username, key)
        return {"ok": True, "connection": conn, "message": f"kaggle.json read & encrypted! Username: {username}"}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/kaggle/test")
async def test_kaggle(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return await test_kaggle_connection(db)


@router.delete("/kaggle")
def remove_kaggle(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return {"ok": True, "connection": delete_connection(db, "kaggle")}


# --- Google OAuth (YouTube + Drive) ---
@router.post("/google/credentials")
def save_google_creds(
    body: GoogleClientRequest,
    request: Request,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        conn = save_google_oauth_client(db, body.client_id, body.client_secret)
        conn["redirect_uri"] = _google_redirect_uri(request)
        return {"ok": True, "connection": conn, "message": "Google OAuth details save ho gaye! Ab 'Connect YouTube & Drive' dabayein."}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/google/authorize")
def authorize_google(
    request: Request,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        url = build_google_authorize_url(db, _google_redirect_uri(request))
        return {"ok": True, "authorize_url": url}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/google/callback")
async def google_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    if error:
        return RedirectResponse(url="/?tab=connect&oauth=error&msg=Google+login+cancel+hua", status_code=302)
    if not code or not state:
        return RedirectResponse(url="/?tab=connect&oauth=error&msg=OAuth+parameters+missing", status_code=302)
    try:
        result = await complete_google_oauth_callback(db, code, state)
        if result.get("ok"):
            return RedirectResponse(url="/?tab=connect&oauth=success", status_code=302)
        return RedirectResponse(url="/?tab=connect&oauth=error&msg=Channel+verification+failed", status_code=302)
    except ValueError:
        return RedirectResponse(url="/?tab=connect&oauth=error&msg=OAuth+token+exchange+failed", status_code=302)


@router.post("/google/test")
async def test_google(
    request: Request,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    res = await test_google_connection(db)
    if res.get("connection"):
        res["connection"]["redirect_uri"] = _google_redirect_uri(request)
    return res


@router.get("/google/drive-folders")
async def get_drive_folders(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        return {"ok": True, "folders": await list_drive_folders(db)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/google/drive-folders/ensure")
async def ensure_drive_folders(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        folders = await ensure_drive_autopilot_folders(db)
        app_settings = get_or_create_app_settings(db)
        app_settings.drive_input_folder_id = folders["input_folder_id"]
        app_settings.drive_input_folder_name = folders["input_folder_name"]
        app_settings.drive_output_folder_id = folders["output_folder_id"]
        app_settings.drive_output_folder_name = folders["output_folder_name"]
        db.commit()
        return {"ok": True, "folders": folders, "message": "Google Drive Input aur Output folders ready ho gaye!"}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/google")
def remove_google(
    request: Request,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    conn = delete_connection(db, "google")
    conn["redirect_uri"] = _google_redirect_uri(request)
    return {"ok": True, "connection": conn}


# --- Groq ---
@router.post("/groq")
def save_groq(
    body: AiKeySaveRequest,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        conn = save_groq_credentials(db, body.api_key, body.model)
        return {"ok": True, "connection": conn, "message": "Groq settings encrypted & saved!"}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/groq/test")
async def test_groq(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return await test_groq_connection(db)


@router.delete("/groq")
def remove_groq(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return {"ok": True, "connection": delete_connection(db, "groq")}


# --- Gemini ---
@router.post("/gemini")
def save_gemini(
    body: AiKeySaveRequest,
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        conn = save_gemini_credentials(db, body.api_key, body.model)
        return {"ok": True, "connection": conn, "message": "Gemini settings encrypted & saved!"}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/gemini/test")
async def test_gemini(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return await test_gemini_connection(db)


@router.delete("/gemini")
def remove_gemini(
    _admin: AdminUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return {"ok": True, "connection": delete_connection(db, "gemini")}
