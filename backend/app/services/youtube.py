"""YouTube Data API v3 upload, processing status poller, custom thumbnail-after-processing,
upload-mode mapping, quota guard, and retry backoff.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from app.models import AppSettings, Clip
from app.security import redact_secrets
from app.services.connections import get_valid_google_access_token
from app.services.logging_service import record_log
from app.services.quota import check_yt_upload_quota, record_yt_upload_usage
from app.services.settings_service import get_or_create_app_settings

IST = ZoneInfo("Asia/Kolkata")
YT_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
YT_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
YT_THUMBNAIL_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"


def compute_scheduled_publish_iso(time_ist: str, now_utc: datetime | None = None) -> str:
    """Return next occurrence of HH:MM Asia/Kolkata as RFC3339 UTC string for YouTube publishAt."""
    now_ist = (now_utc or datetime.now(timezone.utc)).astimezone(IST)
    try:
        hh, mm = [int(x) for x in time_ist.strip().split(":", 1)]
    except Exception:
        hh, mm = 18, 0
    candidate = now_ist.replace(hour=hh, minute=mm, second=0, microsecond=0)
    # YouTube requires publishAt to be safely in the future (at least 15 mins ahead)
    if candidate <= now_ist + timedelta(minutes=15):
        candidate += timedelta(days=1)
    return candidate.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_upload_privacy(settings: AppSettings, now_utc: datetime | None = None) -> tuple[str, str]:
    """Map user-selected upload_mode to YouTube API (privacyStatus, publishAt)."""
    mode = settings.upload_mode or "private_approve"
    if mode == "auto_public":
        return "public", ""
    if mode == "auto_unlisted":
        return "unlisted", ""
    if mode == "scheduled":
        return "private", compute_scheduled_publish_iso(settings.scheduled_publish_time_ist, now_utc)
    # private_approve (default safe mode)
    return "private", ""


def should_auto_upload(settings: AppSettings, clip: Clip) -> bool:
    """Only auto-upload non-demo clips when user explicitly turned off approve-first mode."""
    if clip.is_demo:
        return False
    return settings.upload_mode in ("auto_public", "auto_unlisted", "scheduled")


def build_video_metadata(clip: Clip, privacy_status: str, publish_at: str = "") -> dict[str, Any]:
    tags: list[str] = []
    try:
        raw_tags = json.loads(clip.hashtags_json or "[]")
        tags = [str(t).lstrip("#").strip() for t in raw_tags if str(t).strip()][:15]
    except Exception:
        pass
    if "shorts" not in [t.lower() for t in tags]:
        tags.append("Shorts")

    hashtags_line = " ".join(f"#{t}" for t in tags[:8])
    full_desc = (clip.description or "").strip()
    if hashtags_line and hashtags_line.split()[0] not in full_desc:
        full_desc = f"{full_desc}\n\n{hashtags_line}".strip()

    status_body: dict[str, Any] = {
        "privacyStatus": privacy_status,
        "selfDeclaredMadeForKids": bool(clip.made_for_kids),
    }
    if publish_at:
        status_body["publishAt"] = publish_at
    if clip.ai_disclosure:
        status_body["containsSyntheticMedia"] = True

    title = (clip.title or "YT Short").strip()[:100]
    return {
        "snippet": {
            "title": title,
            "description": full_desc[:4900],
            "tags": tags,
            "categoryId": "22",
            "defaultLanguage": "hi",
        },
        "status": status_body,
    }


def _compute_backoff_next_retry(attempts: int) -> datetime:
    delay_minutes = min(60, 2 ** max(0, attempts))
    return datetime.now(timezone.utc) + timedelta(minutes=delay_minutes)


async def upload_clip_to_youtube(
    db: Session,
    clip: Clip,
    *,
    force_privacy: str | None = None,
    force_publish_at: str | None = None,
) -> dict[str, Any]:
    """Perform official resumable upload of a single Short via YouTube Data API v3."""
    if clip.is_demo:
        return {
            "ok": False,
            "blocked_demo": True,
            "message": "DEMO clip YouTube par kabhi upload nahi ho sakta. Pehle real accounts connect karein aur apni video add karein.",
        }

    if clip.youtube_video_id:
        return {
            "ok": True,
            "already_uploaded": True,
            "youtube_video_id": clip.youtube_video_id,
            "youtube_url": clip.youtube_url,
            "message": "Ye clip pehle hi upload ho chuka hai (duplicate roka gaya).",
        }

    if not clip.video_path or not Path(clip.video_path).exists():
        msg = "Video file server par nahi mili. Google Drive Output folder check karein ya clip dubara sync karein."
        clip.status = "failed"
        clip.error_hinglish = msg
        db.commit()
        record_log(db, "youtube", msg, level="ERROR", clip_id=clip.id)
        return {"ok": False, "message": msg}

    # Quota guard
    allowed, quota_msg, _ = check_yt_upload_quota(db)
    if not allowed:
        clip.status = "quota_paused"
        clip.error_hinglish = quota_msg
        db.commit()
        record_log(db, "quota", quota_msg, level="WARNING", clip_id=clip.id)
        return {"ok": False, "quota_paused": True, "message": quota_msg}

    try:
        access_token = await get_valid_google_access_token(db)
    except ValueError as exc:
        clip.status = "failed"
        clip.error_hinglish = str(exc)
        db.commit()
        return {"ok": False, "message": str(exc)}

    app_settings = get_or_create_app_settings(db)
    privacy, publish_at = resolve_upload_privacy(app_settings)
    if force_privacy:
        privacy = force_privacy
    if force_publish_at is not None:
        publish_at = force_publish_at

    metadata = build_video_metadata(clip, privacy, publish_at)
    video_bytes = Path(clip.video_path).read_bytes()

    clip.status = "uploading"
    clip.upload_attempts += 1
    clip.upload_mode_used = app_settings.upload_mode
    clip.scheduled_publish_at = publish_at
    clip.error_hinglish = ""
    db.commit()

    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            # Step 1: Initiate resumable upload session
            init_resp = await client.post(
                YT_UPLOAD_URL,
                params={"uploadType": "resumable", "part": "snippet,status"},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json; charset=UTF-8",
                    "X-Upload-Content-Length": str(len(video_bytes)),
                    "X-Upload-Content-Type": "video/mp4",
                },
                json=metadata,
            )
            if init_resp.status_code == 403 and "quotaExceeded" in init_resp.text:
                msg = "YouTube API daily upload quota poora ho gaya (100/day). Pacific Time midnight ke baad auto retry hoga."
                clip.status = "quota_paused"
                clip.error_hinglish = msg
                db.commit()
                record_log(db, "quota", msg, level="WARNING", clip_id=clip.id)
                return {"ok": False, "quota_paused": True, "message": msg}

            if init_resp.status_code not in (200, 201):
                detail = redact_secrets(init_resp.text[:400])
                msg = f"YouTube upload start nahi ho saka (HTTP {init_resp.status_code}). Retry schedule kar diya gaya."
                clip.status = "failed"
                clip.error_hinglish = msg
                clip.error_detail = detail
                if clip.upload_attempts < 3:
                    clip.next_retry_at = _compute_backoff_next_retry(clip.upload_attempts)
                db.commit()
                record_log(db, "youtube", msg, level="ERROR", detail=detail, clip_id=clip.id)
                return {"ok": False, "message": msg}

            upload_location = init_resp.headers.get("Location", "")
            if not upload_location:
                msg = "YouTube resumable upload URL nahi mila."
                clip.status = "failed"
                clip.error_hinglish = msg
                db.commit()
                return {"ok": False, "message": msg}

            # Step 2: Upload MP4 bytes
            put_resp = await client.put(
                upload_location,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(video_bytes)),
                },
                content=video_bytes,
            )
            if put_resp.status_code not in (200, 201):
                detail = redact_secrets(put_resp.text[:400])
                msg = f"Video upload fail hua (HTTP {put_resp.status_code}). Backoff ke baad retry hoga."
                clip.status = "failed"
                clip.error_hinglish = msg
                clip.error_detail = detail
                if clip.upload_attempts < 3:
                    clip.next_retry_at = _compute_backoff_next_retry(clip.upload_attempts)
                db.commit()
                record_log(db, "youtube", msg, level="ERROR", detail=detail, clip_id=clip.id)
                return {"ok": False, "message": msg}

            yt_data = put_resp.json()
            yt_id = yt_data.get("id", "")
            yt_url = f"https://www.youtube.com/shorts/{yt_id}" if yt_id else ""

            clip.youtube_video_id = yt_id
            clip.youtube_url = yt_url
            clip.status = "processing_yt"
            clip.next_retry_at = None
            clip.error_hinglish = ""
            db.commit()

            record_yt_upload_usage(db, uploads=1, units=1)
            msg = f"Short YouTube par upload ho gaya! Processing complete hone ke baad thumbnail set hoga ({yt_url})."
            record_log(db, "youtube", msg, clip_id=clip.id)
            return {
                "ok": True,
                "youtube_video_id": yt_id,
                "youtube_url": yt_url,
                "status": "processing_yt",
                "message": msg,
            }
    except Exception as exc:
        detail = redact_secrets(str(exc))
        msg = "YouTube upload ke dauran network error aaya. Retry schedule kar diya gaya hai."
        clip.status = "failed"
        clip.error_hinglish = msg
        clip.error_detail = detail
        if clip.upload_attempts < 3:
            clip.next_retry_at = _compute_backoff_next_retry(clip.upload_attempts)
        db.commit()
        record_log(db, "youtube", msg, level="ERROR", detail=detail, clip_id=clip.id)
        return {"ok": False, "message": msg}


async def poll_and_apply_thumbnail(db: Session, clip: Clip) -> dict[str, Any]:
    """Check YouTube processingDetails; call thumbnails.set ONLY after processing succeeds."""
    if clip.is_demo or not clip.youtube_video_id:
        return {"ok": False, "message": "No live YouTube video ID to poll."}

    try:
        access_token = await get_valid_google_access_token(db)
    except ValueError as exc:
        return {"ok": False, "message": str(exc)}

    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=30.0) as client:
        status_resp = await client.get(
            YT_VIDEOS_URL,
            params={"part": "processingDetails,status", "id": clip.youtube_video_id},
            headers=headers,
        )
        if status_resp.status_code != 200:
            return {"ok": False, "message": f"Processing status check failed (HTTP {status_resp.status_code})."}

        items = status_resp.json().get("items") or []
        if not items:
            return {"ok": False, "status": "processing_yt", "message": "Video abhi YouTube par index ho raha hai."}

        proc = items[0].get("processingDetails") or {}
        proc_status = proc.get("processingStatus", "")
        if proc_status in ("processing", "pending", ""):
            return {"ok": True, "status": "processing_yt", "processing_status": proc_status or "processing"}

        if proc_status == "failed":
            msg = "YouTube video processing fail ho gayi. File format/duration check karein."
            clip.status = "failed"
            clip.error_hinglish = msg
            db.commit()
            record_log(db, "youtube", msg, level="ERROR", clip_id=clip.id)
            return {"ok": False, "status": "failed", "message": msg}

        # Processing succeeded! Now apply custom thumbnail if present and not yet applied.
        if clip.thumbnail_path and Path(clip.thumbnail_path).exists() and not clip.thumbnail_applied:
            thumb_bytes = Path(clip.thumbnail_path).read_bytes()
            mime = "image/jpeg" if clip.thumbnail_path.lower().endswith((".jpg", ".jpeg")) else "image/png"
            t_resp = await client.post(
                YT_THUMBNAIL_URL,
                params={"videoId": clip.youtube_video_id},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": mime,
                },
                content=thumb_bytes,
            )
            if t_resp.status_code in (200, 201):
                clip.thumbnail_applied = True
                clip.thumbnail_warning = ""
                clip.status = "completed"
                db.commit()
                record_yt_upload_usage(db, uploads=0, units=50)
                record_log(db, "youtube", "Custom thumbnail successfully set ho gaya!", clip_id=clip.id)
                return {"ok": True, "status": "completed", "thumbnail_applied": True}

            if t_resp.status_code == 403:
                warn = (
                    "Custom thumbnail set nahi ho saka — shayad aapka YouTube channel phone-verified nahi hai. "
                    "YouTube Studio > Settings > Channel > Feature eligibility me phone verify karein."
                )
                clip.thumbnail_warning = warn
                clip.status = "completed"
                db.commit()
                record_log(db, "youtube", warn, level="WARNING", detail=redact_secrets(t_resp.text[:250]), clip_id=clip.id)
                return {"ok": True, "status": "completed", "thumbnail_applied": False, "warning": warn}

            warn = f"Thumbnail upload warning (HTTP {t_resp.status_code}). Video upload safe hai."
            clip.thumbnail_warning = warn
            clip.status = "completed"
            db.commit()
            record_log(db, "youtube", warn, level="WARNING", clip_id=clip.id)
            return {"ok": True, "status": "completed", "thumbnail_applied": False, "warning": warn}

        clip.status = "completed"
        db.commit()
        return {"ok": True, "status": "completed", "thumbnail_applied": clip.thumbnail_applied}
