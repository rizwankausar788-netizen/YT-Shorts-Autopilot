"""Encrypted external account connections and real API verification tests.

Supports:
- Kaggle: username + API token (supports both KGAT_ bearer token and legacy key / kaggle.json)
- Google (YouTube + Drive): OAuth 2.0 Web Client flow with token refresh, channel info, Drive folders
- Groq: API key verification + live active model discovery
- Gemini: optional fallback API key verification + live model discovery
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Connection, OAuthState
from app.security import decrypt_json, encrypt_json, mask_secret, redact_secrets
from app.services.logging_service import record_log

GOOGLE_OAUTH_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/drive.readonly",
]

GROQ_API_BASE = "https://api.groq.com/openai/v1"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
KAGGLE_API_BASE = "https://www.kaggle.com/api/v1"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
YT_API_BASE = "https://www.googleapis.com/youtube/v3"
DRIVE_API_BASE = "https://www.googleapis.com/drive/v3"

# Fallback curated lists if live discovery returns empty or before key is added
DEFAULT_GROQ_MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
]
DEFAULT_GEMINI_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-helium",
]


def _get_or_create_conn(db: Session, provider: str) -> Connection:
    row = db.query(Connection).filter(Connection.provider == provider).first()
    if row is None:
        row = Connection(provider=provider, status="disconnected")
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def get_decrypted_payload(db: Session, provider: str) -> dict[str, Any]:
    row = db.query(Connection).filter(Connection.provider == provider).first()
    if row is None or not row.encrypted_payload:
        return {}
    return decrypt_json(row.encrypted_payload)


def serialize_connection(row: Connection, *, redirect_uri: str = "") -> dict[str, Any]:
    """Return ONLY safe masked metadata — never secrets!"""
    try:
        extra = json.loads(row.extra_json or "{}")
    except json.JSONDecodeError:
        extra = {}
    data: dict[str, Any] = {
        "provider": row.provider,
        "status": row.status,
        "masked_summary": row.masked_summary,
        "account_label": row.account_label,
        "avatar_url": row.avatar_url,
        "selected_model": row.selected_model,
        "extra": extra,
        "last_tested_at": row.last_tested_at.isoformat() if row.last_tested_at else None,
        "last_error_hinglish": row.last_error_hinglish,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "has_credentials": bool(row.encrypted_payload),
    }
    if row.provider == "google" and redirect_uri:
        data["redirect_uri"] = redirect_uri
    return data


def list_all_connections(db: Session, redirect_uri: str = "") -> list[dict[str, Any]]:
    providers = ["kaggle", "google", "groq", "gemini"]
    return [serialize_connection(_get_or_create_conn(db, p), redirect_uri=redirect_uri) for p in providers]


def delete_connection(db: Session, provider: str) -> dict[str, Any]:
    row = _get_or_create_conn(db, provider)
    row.encrypted_payload = ""
    row.masked_summary = ""
    row.status = "disconnected"
    row.account_label = ""
    row.avatar_url = ""
    row.extra_json = "{}"
    row.last_tested_at = None
    row.last_error_hinglish = ""
    db.commit()
    db.refresh(row)
    record_log(db, "connection", f"{provider.upper()} account disconnect/delete kar diya gaya.")
    return serialize_connection(row)


# ---------------------------------------------------------------------------
# 1. KAGGLE
# ---------------------------------------------------------------------------
def save_kaggle_credentials(db: Session, username: str, token: str, auth_mode: str = "auto") -> dict[str, Any]:
    uname = username.strip()
    tok = token.strip()
    if not uname or not tok:
        raise ValueError("Kaggle username aur API token dono zaroori hain.")
    if auth_mode == "auto":
        auth_mode = "bearer" if tok.startswith("KGAT_") else "basic"

    row = _get_or_create_conn(db, "kaggle")
    row.encrypted_payload = encrypt_json({"username": uname, "token": tok, "auth_mode": auth_mode})
    row.masked_summary = f"{uname} / {mask_secret(tok, 4, 4)}"
    row.account_label = uname
    row.status = "pending_test"
    row.last_error_hinglish = ""
    row.extra_json = json.dumps({"auth_mode": auth_mode})
    db.commit()
    db.refresh(row)
    record_log(db, "connection", f"Kaggle credentials saved (username: {uname}). Ab 'Test Connection' dabayein.")
    return serialize_connection(row)


def parse_kaggle_json_bytes(raw_bytes: bytes) -> tuple[str, str]:
    try:
        obj = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise ValueError("Ye valid kaggle.json file nahi hai. Dubara download karke upload karein.") from exc
    username = str(obj.get("username", "")).strip()
    key = str(obj.get("key") or obj.get("token") or "").strip()
    if not username or not key:
        raise ValueError("kaggle.json me 'username' ya 'key' missing hai.")
    return username, key


async def test_kaggle_connection(db: Session) -> dict[str, Any]:
    row = _get_or_create_conn(db, "kaggle")
    payload = get_decrypted_payload(db, "kaggle")
    if not payload.get("username") or not payload.get("token"):
        row.status = "error"
        row.last_error_hinglish = "Kaggle connect nahi hai — Connect Accounts me jaakar token ya kaggle.json dalo."
        db.commit()
        return {"ok": False, "message": row.last_error_hinglish, "connection": serialize_connection(row)}

    uname = payload["username"]
    tok = payload["token"]
    auth_mode = payload.get("auth_mode") or ("bearer" if tok.startswith("KGAT_") else "basic")

    headers = {"Accept": "application/json"}
    auth = None
    if auth_mode == "bearer" or tok.startswith("KGAT_"):
        headers["Authorization"] = f"Bearer {tok}"
    else:
        auth = (uname, tok)

    now = datetime.now(timezone.utc)
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                f"{KAGGLE_API_BASE}/kernels/list",
                params={"mine": "true", "pageSize": 1},
                headers=headers,
                auth=auth,
            )
        if resp.status_code == 200:
            row.status = "connected"
            row.account_label = uname
            row.last_tested_at = now
            row.last_error_hinglish = ""
            extra = {"auth_mode": auth_mode, "verified_endpoint": "kernels/list"}
            row.extra_json = json.dumps(extra)
            db.commit()
            db.refresh(row)
            msg = f"Kaggle connected! Username verified: {uname}"
            record_log(db, "connection", msg)
            return {"ok": True, "message": msg, "username": uname, "connection": serialize_connection(row)}
        if resp.status_code in (401, 403):
            row.status = "error"
            row.last_tested_at = now
            row.last_error_hinglish = "Kaggle username ya API token galat hai (401/403). Kaggle Settings se naya token banakar paste karein."
            db.commit()
            record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=f"HTTP {resp.status_code}")
            return {"ok": False, "message": row.last_error_hinglish, "connection": serialize_connection(row)}

        row.status = "error"
        row.last_tested_at = now
        row.last_error_hinglish = f"Kaggle API ne error diya (HTTP {resp.status_code}). Thodi der baad retry karein."
        db.commit()
        record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=redact_secrets(resp.text[:300]))
        return {"ok": False, "message": row.last_error_hinglish, "connection": serialize_connection(row)}
    except Exception as exc:
        row.status = "error"
        row.last_tested_at = now
        row.last_error_hinglish = "Kaggle server se connect nahi ho paaya. Internet connection check karke dubara try karein."
        db.commit()
        record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=redact_secrets(str(exc)))
        return {"ok": False, "message": row.last_error_hinglish, "connection": serialize_connection(row)}


# ---------------------------------------------------------------------------
# 2. GROQ
# ---------------------------------------------------------------------------
def save_groq_credentials(db: Session, api_key: str, model: str | None = None) -> dict[str, Any]:
    cfg = get_settings()
    row = _get_or_create_conn(db, "groq")
    existing = get_decrypted_payload(db, "groq")
    key = api_key.strip() if api_key.strip() else existing.get("api_key", "")
    if not key:
        raise ValueError("Groq API key paste karna zaroori hai.")
    chosen_model = (model or row.selected_model or cfg.default_groq_model).strip()
    row.encrypted_payload = encrypt_json({"api_key": key})
    row.masked_summary = mask_secret(key, 4, 4)
    row.selected_model = chosen_model
    if api_key.strip():
        row.status = "pending_test"
    row.last_error_hinglish = ""
    db.commit()
    db.refresh(row)
    record_log(db, "connection", f"Groq API key save ho gayi (model: {chosen_model}).")
    return serialize_connection(row)


async def test_groq_connection(db: Session) -> dict[str, Any]:
    cfg = get_settings()
    row = _get_or_create_conn(db, "groq")
    payload = get_decrypted_payload(db, "groq")
    api_key = payload.get("api_key", "")
    if not api_key:
        row.status = "error"
        row.last_error_hinglish = "Groq API key saved nahi hai — pehle key paste karke Save karein."
        db.commit()
        return {"ok": False, "message": row.last_error_hinglish, "models": DEFAULT_GROQ_MODELS, "connection": serialize_connection(row)}

    now = datetime.now(timezone.utc)
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                f"{GROQ_API_BASE}/models",
                headers={"Authorization": f"Bearer {api_key}"},
            )
        if resp.status_code == 200:
            body = resp.json()
            raw_models = body.get("data") or []
            # Filter out whisper/tts/guard audio-only models for viral moment scoring dropdown
            skip_tokens = ("whisper", "tts", "orpheus", "guard", "embed", "playai")
            chat_models = sorted(
                {
                    m["id"]
                    for m in raw_models
                    if isinstance(m, dict)
                    and m.get("id")
                    and not any(tok in m["id"].lower() for tok in skip_tokens)
                }
            )
            if not chat_models:
                chat_models = list(DEFAULT_GROQ_MODELS)

            chosen = row.selected_model or cfg.default_groq_model
            if chosen not in chat_models:
                chosen = cfg.default_groq_model if cfg.default_groq_model in chat_models else chat_models[0]

            row.status = "connected"
            row.selected_model = chosen
            row.account_label = f"{len(chat_models)} active models"
            row.last_tested_at = now
            row.last_error_hinglish = ""
            row.extra_json = json.dumps({"available_models": chat_models[:40]})
            db.commit()
            db.refresh(row)
            msg = f"Groq connected! {len(chat_models)} active models mil gaye. Default: {chosen}"
            record_log(db, "connection", msg)
            return {"ok": True, "message": msg, "models": chat_models[:40], "connection": serialize_connection(row)}

        row.status = "error"
        row.last_tested_at = now
        if resp.status_code in (401, 403):
            row.last_error_hinglish = "Groq API key invalid hai. Groq Console se sahi key copy karke paste karein."
        else:
            row.last_error_hinglish = f"Groq API error (HTTP {resp.status_code}). Thodi der baad dubara try karein."
        db.commit()
        record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=redact_secrets(resp.text[:300]))
        return {"ok": False, "message": row.last_error_hinglish, "models": DEFAULT_GROQ_MODELS, "connection": serialize_connection(row)}
    except Exception as exc:
        row.status = "error"
        row.last_tested_at = now
        row.last_error_hinglish = "Groq API se connect nahi ho paaya. Network check karke retry karein."
        db.commit()
        record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=redact_secrets(str(exc)))
        return {"ok": False, "message": row.last_error_hinglish, "models": DEFAULT_GROQ_MODELS, "connection": serialize_connection(row)}


# ---------------------------------------------------------------------------
# 3. GEMINI (Optional Fallback)
# ---------------------------------------------------------------------------
def save_gemini_credentials(db: Session, api_key: str, model: str | None = None) -> dict[str, Any]:
    cfg = get_settings()
    row = _get_or_create_conn(db, "gemini")
    existing = get_decrypted_payload(db, "gemini")
    key = api_key.strip() if api_key.strip() else existing.get("api_key", "")
    if not key:
        raise ValueError("Gemini API key paste karna zaroori hai.")
    chosen_model = (model or row.selected_model or cfg.default_gemini_model).strip()
    row.encrypted_payload = encrypt_json({"api_key": key})
    row.masked_summary = mask_secret(key, 4, 4)
    row.selected_model = chosen_model
    if api_key.strip():
        row.status = "pending_test"
    row.last_error_hinglish = ""
    db.commit()
    db.refresh(row)
    record_log(db, "connection", f"Gemini fallback API key save ho gayi (model: {chosen_model}).")
    return serialize_connection(row)


async def test_gemini_connection(db: Session) -> dict[str, Any]:
    cfg = get_settings()
    row = _get_or_create_conn(db, "gemini")
    payload = get_decrypted_payload(db, "gemini")
    api_key = payload.get("api_key", "")
    if not api_key:
        row.status = "error"
        row.last_error_hinglish = "Gemini API key saved nahi hai — pehle key paste karke Save karein."
        db.commit()
        return {"ok": False, "message": row.last_error_hinglish, "models": DEFAULT_GEMINI_MODELS, "connection": serialize_connection(row)}

    now = datetime.now(timezone.utc)
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(f"{GEMINI_API_BASE}/models", params={"key": api_key})
        if resp.status_code == 200:
            body = resp.json()
            models = sorted(
                {
                    m["name"].replace("models/", "")
                    for m in (body.get("models") or [])
                    if isinstance(m, dict)
                    and m.get("name", "").startswith("models/gemini")
                    and "generateContent" in (m.get("supportedGenerationMethods") or [])
                    and not any(x in m["name"].lower() for x in ("tts", "image", "live", "embedding"))
                }
            )
            if not models:
                models = list(DEFAULT_GEMINI_MODELS)
            chosen = row.selected_model or cfg.default_gemini_model
            if chosen not in models:
                chosen = cfg.default_gemini_model if cfg.default_gemini_model in models else models[0]
            row.status = "connected"
            row.selected_model = chosen
            row.account_label = f"{len(models)} active models"
            row.last_tested_at = now
            row.last_error_hinglish = ""
            row.extra_json = json.dumps({"available_models": models[:40]})
            db.commit()
            db.refresh(row)
            msg = f"Gemini connected! {len(models)} active models mil gaye."
            record_log(db, "connection", msg)
            return {"ok": True, "message": msg, "models": models[:40], "connection": serialize_connection(row)}

        row.status = "error"
        row.last_tested_at = now
        if resp.status_code in (400, 401, 403):
            row.last_error_hinglish = "Gemini API key invalid hai. Google AI Studio se nayi key copy karein."
        else:
            row.last_error_hinglish = f"Gemini API error (HTTP {resp.status_code}). Thodi der baad retry karein."
        db.commit()
        record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=redact_secrets(resp.text[:300]))
        return {"ok": False, "message": row.last_error_hinglish, "models": DEFAULT_GEMINI_MODELS, "connection": serialize_connection(row)}
    except Exception as exc:
        row.status = "error"
        row.last_tested_at = now
        row.last_error_hinglish = "Gemini API se connect nahi ho paaya. Network check karein."
        db.commit()
        record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=redact_secrets(str(exc)))
        return {"ok": False, "message": row.last_error_hinglish, "models": DEFAULT_GEMINI_MODELS, "connection": serialize_connection(row)}


# ---------------------------------------------------------------------------
# 4. GOOGLE OAUTH (YouTube Data API v3 + Google Drive API)
# ---------------------------------------------------------------------------
def save_google_oauth_client(db: Session, client_id: str, client_secret: str) -> dict[str, Any]:
    cid = client_id.strip()
    csec = client_secret.strip()
    if not cid:
        raise ValueError("Google Client ID paste karna zaroori hai.")
    row = _get_or_create_conn(db, "google")
    existing = get_decrypted_payload(db, "google")
    secret_to_save = csec or existing.get("client_secret", "")
    if not secret_to_save:
        raise ValueError("Google Client Secret paste karna zaroori hai.")

    existing.update({"client_id": cid, "client_secret": secret_to_save})
    row.encrypted_payload = encrypt_json(existing)
    row.masked_summary = f"ID: {mask_secret(cid, 6, 8)} / Secret: {mask_secret(secret_to_save, 4, 4)}"
    if not existing.get("refresh_token"):
        row.status = "pending_oauth"
    row.last_error_hinglish = ""
    db.commit()
    db.refresh(row)
    record_log(db, "connection", "Google Client ID aur Secret save ho gaye. Ab 'Connect YouTube & Drive' dabayein.")
    return serialize_connection(row)


def build_google_authorize_url(db: Session, redirect_uri: str) -> str:
    payload = get_decrypted_payload(db, "google")
    client_id = payload.get("client_id", "")
    if not client_id or not payload.get("client_secret"):
        raise ValueError("Pehle Google Client ID aur Client Secret save karein.")

    state = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(minutes=15)
    db.add(OAuthState(state=state, provider="google", redirect_uri=redirect_uri, expires_at=expires))
    db.commit()

    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(GOOGLE_OAUTH_SCOPES),
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def complete_google_oauth_callback(db: Session, code: str, state: str) -> dict[str, Any]:
    state_row = db.get(OAuthState, state)
    if state_row is None or state_row.provider != "google":
        raise ValueError("OAuth session invalid ya expire ho gaya hai. Dubara 'Connect YouTube' dabayein.")
    expires_at = state_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    redirect_uri = state_row.redirect_uri
    db.delete(state_row)
    db.commit()
    if expires_at < datetime.now(timezone.utc):
        raise ValueError("OAuth login link expire ho gaya (15 min limit). Dubara try karein.")

    row = _get_or_create_conn(db, "google")
    payload = get_decrypted_payload(db, "google")
    if not payload.get("client_id") or not payload.get("client_secret"):
        raise ValueError("Google Client ID/Secret missing hai.")

    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": payload["client_id"],
                "client_secret": payload["client_secret"],
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    if resp.status_code != 200:
        row.status = "error"
        row.last_error_hinglish = "Google token exchange fail ho gaya. Redirect URI aur Client Secret check karein."
        db.commit()
        record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=redact_secrets(resp.text[:300]))
        raise ValueError(row.last_error_hinglish)

    tok = resp.json()
    access_token = tok.get("access_token", "")
    refresh_token = tok.get("refresh_token") or payload.get("refresh_token", "")
    expires_in = int(tok.get("expires_in", 3600))
    expiry_ts = (datetime.now(timezone.utc) + timedelta(seconds=expires_in - 60)).isoformat()

    payload.update(
        {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_expiry": expiry_ts,
            "scope": tok.get("scope", ""),
        }
    )
    row.encrypted_payload = encrypt_json(payload)
    row.last_error_hinglish = ""
    db.commit()

    # Fetch channel info & verify immediately
    result = await test_google_connection(db)
    return result


async def get_valid_google_access_token(db: Session) -> str:
    row = _get_or_create_conn(db, "google")
    payload = get_decrypted_payload(db, "google")
    access_token = payload.get("access_token", "")
    expiry_str = payload.get("token_expiry", "")
    if access_token and expiry_str:
        try:
            expiry = datetime.fromisoformat(expiry_str)
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            if expiry > datetime.now(timezone.utc) + timedelta(seconds=30):
                return access_token
        except Exception:
            pass

    refresh_token = payload.get("refresh_token", "")
    if not refresh_token:
        raise ValueError("YouTube/Google connect nahi hai — Connect Accounts me jaakar 'Connect YouTube' dabayein.")

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": payload.get("client_id", ""),
                "client_secret": payload.get("client_secret", ""),
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
    if resp.status_code != 200:
        row.status = "error"
        row.last_error_hinglish = (
            "Google login expire ho gaya hai (Testing mode me 7 din baad expire hota hai). "
            "Connect Accounts me jaakar dubara Connect karein aur OAuth app ko 'In production' publish karein."
        )
        db.commit()
        record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=redact_secrets(resp.text[:300]))
        raise ValueError(row.last_error_hinglish)

    tok = resp.json()
    new_access = tok["access_token"]
    expires_in = int(tok.get("expires_in", 3600))
    payload["access_token"] = new_access
    payload["token_expiry"] = (datetime.now(timezone.utc) + timedelta(seconds=expires_in - 60)).isoformat()
    row.encrypted_payload = encrypt_json(payload)
    db.commit()
    return new_access


async def test_google_connection(db: Session) -> dict[str, Any]:
    row = _get_or_create_conn(db, "google")
    now = datetime.now(timezone.utc)
    try:
        token = await get_valid_google_access_token(db)
    except ValueError as exc:
        return {"ok": False, "message": str(exc), "connection": serialize_connection(row)}

    headers = {"Authorization": f"Bearer {token}"}
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            ch_resp = await client.get(
                f"{YT_API_BASE}/channels",
                params={"part": "snippet,statistics", "mine": "true"},
                headers=headers,
            )
            drive_resp = await client.get(
                f"{DRIVE_API_BASE}/about",
                params={"fields": "user(displayName,emailAddress)"},
                headers=headers,
            )
        if ch_resp.status_code != 200:
            row.status = "error"
            row.last_tested_at = now
            row.last_error_hinglish = (
                "YouTube Data API v3 access fail hua. Google Cloud Console me YouTube Data API v3 enable karein."
            )
            db.commit()
            record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=redact_secrets(ch_resp.text[:300]))
            return {"ok": False, "message": row.last_error_hinglish, "connection": serialize_connection(row)}

        items = ch_resp.json().get("items") or []
        if not items:
            row.status = "connected"
            row.account_label = "Google Connected (No YT Channel)"
            row.avatar_url = ""
            extra = {"warning": "Is Google account par abhi koi YouTube channel nahi bana hai."}
        else:
            ch = items[0]
            snippet = ch.get("snippet") or {}
            stats = ch.get("statistics") or {}
            row.account_label = snippet.get("title", "YouTube Channel")
            thumbs = snippet.get("thumbnails") or {}
            row.avatar_url = (thumbs.get("medium") or thumbs.get("default") or {}).get("url", "")
            extra = {
                "channel_id": ch.get("id", ""),
                "subscriber_count": stats.get("subscriberCount", ""),
                "video_count": stats.get("videoCount", ""),
                "drive_ok": drive_resp.status_code == 200,
                "drive_email": (drive_resp.json().get("user") or {}).get("emailAddress", "")
                if drive_resp.status_code == 200
                else "",
            }
            if drive_resp.status_code != 200:
                extra["drive_warning"] = "Google Drive API enable nahi hai — Backup & Input folder ke liye Drive API on karein."

        row.status = "connected"
        row.last_tested_at = now
        row.last_error_hinglish = ""
        row.extra_json = json.dumps(extra)
        db.commit()
        db.refresh(row)
        msg = f"YouTube connected: {row.account_label}" + (
            " + Google Drive OK" if extra.get("drive_ok") else " (Drive check warning)"
        )
        record_log(db, "connection", msg)
        return {"ok": True, "message": msg, "connection": serialize_connection(row)}
    except Exception as exc:
        row.status = "error"
        row.last_tested_at = now
        row.last_error_hinglish = "Google/YouTube API check fail hua. Internet ya API enable settings check karein."
        db.commit()
        record_log(db, "connection", row.last_error_hinglish, level="ERROR", detail=redact_secrets(str(exc)))
        return {"ok": False, "message": row.last_error_hinglish, "connection": serialize_connection(row)}


async def list_drive_folders(db: Session) -> list[dict[str, str]]:
    token = await get_valid_google_access_token(db)
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"{DRIVE_API_BASE}/files",
            params={
                "q": "mimeType='application/vnd.google-apps.folder' and trashed=false",
                "fields": "files(id,name,parents)",
                "pageSize": 50,
                "orderBy": "modifiedTime desc",
            },
            headers=headers,
        )
    if resp.status_code != 200:
        raise ValueError("Google Drive folders load nahi ho sake — Drive API enabled hai ya nahi check karein.")
    return [{"id": f["id"], "name": f["name"]} for f in (resp.json().get("files") or [])]


async def ensure_drive_autopilot_folders(db: Session) -> dict[str, str]:
    """Create YT Shorts Autopilot / Input and Output folders in Google Drive if missing."""
    token = await get_valid_google_access_token(db)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    async def _find_or_create(client: httpx.AsyncClient, name: str, parent_id: str | None = None) -> str:
        q = f"mimeType='application/vnd.google-apps.folder' and name='{name}' and trashed=false"
        if parent_id:
            q += f" and '{parent_id}' in parents"
        r = await client.get(f"{DRIVE_API_BASE}/files", params={"q": q, "fields": "files(id,name)"}, headers=headers)
        if r.status_code == 200:
            files = r.json().get("files") or []
            if files:
                return files[0]["id"]
        meta: dict[str, Any] = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
        if parent_id:
            meta["parents"] = [parent_id]
        c = await client.post(f"{DRIVE_API_BASE}/files", json=meta, headers=headers)
        if c.status_code not in (200, 201):
            raise ValueError(f"Drive folder '{name}' nahi ban saka (HTTP {c.status_code}).")
        return c.json()["id"]

    async with httpx.AsyncClient(timeout=25.0) as client:
        root_id = await _find_or_create(client, "YT Shorts Autopilot")
        input_id = await _find_or_create(client, "Input", root_id)
        output_id = await _find_or_create(client, "Output", root_id)

    record_log(db, "connection", "Google Drive me 'YT Shorts Autopilot/Input' aur 'Output' folders ready ho gaye.")
    return {
        "root_folder_id": root_id,
        "input_folder_id": input_id,
        "input_folder_name": "YT Shorts Autopilot / Input",
        "output_folder_id": output_id,
        "output_folder_name": "YT Shorts Autopilot / Output",
    }


async def list_drive_videos_in_folder(db: Session, folder_id: str) -> list[dict[str, Any]]:
    token = await get_valid_google_access_token(db)
    headers = {"Authorization": f"Bearer {token}"}
    q = f"'{folder_id}' in parents and mimeType contains 'video/' and trashed=false"
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"{DRIVE_API_BASE}/files",
            params={"q": q, "fields": "files(id,name,size,modifiedTime,mimeType)", "pageSize": 50},
            headers=headers,
        )
    if resp.status_code != 200:
        raise ValueError("Drive Input folder ke videos load nahi ho sake.")
    return resp.json().get("files") or []
