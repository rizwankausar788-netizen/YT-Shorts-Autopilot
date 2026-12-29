"""Comprehensive test suite for YT Shorts Autopilot."""
from __future__ import annotations

import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture()
def isolated_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(data_dir / 'test.db').as_posix()}")
    monkeypatch.setenv("DISABLE_SCHEDULER", "true")
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("MASTER_ENCRYPTION_KEY", raising=False)

    from app.config import reset_settings_cache
    from app.database import reset_db_engine

    reset_settings_cache()
    reset_db_engine()

    from app.main import create_app

    app = create_app()
    with TestClient(app) as client:
        yield client, data_dir

    reset_db_engine()
    reset_settings_cache()


def _setup_and_login(client: TestClient) -> None:
    resp = client.post("/api/auth/setup", json={"username": "admin", "password": "strongpassword123"})
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


# ---------------------------------------------------------------------------
# 1. Encryption, masking & log redaction
# ---------------------------------------------------------------------------
def test_encryption_masking_and_redaction(isolated_app):
    from app.security import decrypt_json, encrypt_json, mask_secret, redact_secrets

    secret_val = "gsk_supersecret1234567890abcdef"
    encrypted = encrypt_json({"api_key": secret_val})
    assert secret_val not in encrypted
    assert decrypt_json(encrypted) == {"api_key": secret_val}

    masked = mask_secret(secret_val, 4, 4)
    assert secret_val not in masked
    assert masked.startswith("gsk_") and masked.endswith("cdef")
    assert "••••" in masked

    raw_log = (
        f"Authorization: Bearer ya29.a0AfH6SMFakeTokenValue123456 "
        f"groq={secret_val} gemini=AIzaSyDummyKeyValue123456789012345 "
        f'kaggle=KGAT_abcdef1234567890 {{"client_secret":"GOCSPX-mySecretValue99999"}}'
    )
    redacted = redact_secrets(raw_log)
    assert secret_val not in redacted
    assert "ya29.a0AfH6SMFakeTokenValue123456" not in redacted
    assert "AIzaSyDummyKeyValue123456789012345" not in redacted
    assert "GOCSPX-mySecretValue99999" not in redacted
    assert "KGAT_abcdef1234567890" not in redacted


# ---------------------------------------------------------------------------
# 2. Admin Auth & Public Access Protection
# ---------------------------------------------------------------------------
def test_admin_auth_flow(isolated_app):
    client, _ = isolated_app
    # Unauthenticated blocked from protected routes
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/connections").status_code == 401

    st = client.get("/api/auth/status").json()
    assert st["needs_setup"] is True
    assert st["authenticated"] is False

    _setup_and_login(client)
    assert client.get("/api/auth/status").json()["authenticated"] is True
    # Second setup rejected
    assert client.post("/api/auth/setup", json={"username": "evil", "password": "password123"}).status_code == 400
    # Logout & login again
    client.post("/api/auth/logout")
    assert client.get("/api/dashboard").status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "strongpassword123"}).status_code == 200


# ---------------------------------------------------------------------------
# 3. Connection Endpoints & Secret Masking (Mocked External APIs)
# ---------------------------------------------------------------------------
@respx.mock
def test_kaggle_save_json_upload_and_test(isolated_app):
    client, _ = isolated_app
    _setup_and_login(client)

    raw_json = json.dumps({"username": "indian_creator", "key": "secretkagglekey123456"}).encode("utf-8")
    up = client.post(
        "/api/connections/kaggle/upload-json",
        files={"file": ("kaggle.json", io.BytesIO(raw_json), "application/json")},
    )
    assert up.status_code == 200
    assert "secretkagglekey123456" not in json.dumps(up.json())
    assert up.json()["connection"]["account_label"] == "indian_creator"

    respx.get("https://www.kaggle.com/api/v1/kernels/list").mock(return_value=httpx.Response(200, json=[]))
    tested = client.post("/api/connections/kaggle/test")
    assert tested.status_code == 200
    assert tested.json()["ok"] is True
    assert tested.json()["username"] == "indian_creator"
    assert tested.json()["connection"]["status"] == "connected"
    assert "secretkagglekey123456" not in json.dumps(tested.json())

    # Invalid token case
    respx.get("https://www.kaggle.com/api/v1/kernels/list").mock(return_value=httpx.Response(401, json={}))
    bad = client.post("/api/connections/kaggle/test")
    assert bad.json()["ok"] is False
    assert bad.json()["connection"]["status"] == "error"


@respx.mock
def test_groq_and_gemini_connection_tests(isolated_app):
    client, _ = isolated_app
    _setup_and_login(client)

    g_key = "gsk_test1234567890abcdef"
    save_g = client.post("/api/connections/groq", json={"api_key": g_key})
    assert save_g.status_code == 200
    assert g_key not in json.dumps(save_g.json())

    respx.get("https://api.groq.com/openai/v1/models").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": "openai/gpt-oss-120b"},
                    {"id": "openai/gpt-oss-20b"},
                    {"id": "whisper-large-v3"},
                ]
            },
        )
    )
    tg = client.post("/api/connections/groq/test").json()
    assert tg["ok"] is True
    assert "openai/gpt-oss-120b" in tg["models"]
    assert "whisper-large-v3" not in tg["models"]  # filtered out
    assert g_key not in json.dumps(tg)

    gem_key = "AIzaSyTestGeminiKey123456789012345"
    client.post("/api/connections/gemini", json={"api_key": gem_key})
    respx.get("https://generativelanguage.googleapis.com/v1beta/models").mock(
        return_value=httpx.Response(
            200,
            json={
                "models": [
                    {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]},
                ]
            },
        )
    )
    tgem = client.post("/api/connections/gemini/test").json()
    assert tgem["ok"] is True
    assert "gemini-3.5-flash-lite" in tgem["models"]
    assert gem_key not in json.dumps(tgem)


@respx.mock
def test_google_oauth_flow_and_channel_fetch(isolated_app):
    client, _ = isolated_app
    _setup_and_login(client)

    client_secret = "GOCSPX-supersecret12345"
    save = client.post(
        "/api/connections/google/credentials",
        json={"client_id": "1234567890.apps.googleusercontent.com", "client_secret": client_secret},
    )
    assert save.status_code == 200
    assert client_secret not in json.dumps(save.json())

    auth_resp = client.get("/api/connections/google/authorize").json()
    assert auth_resp["ok"] is True
    assert "accounts.google.com/o/oauth2/v2/auth" in auth_resp["authorize_url"]
    assert "access_type=offline" in auth_resp["authorize_url"]

    # Extract CSRF state param
    from urllib.parse import parse_qs, urlparse

    state = parse_qs(urlparse(auth_resp["authorize_url"]).query)["state"][0]

    respx.post("https://oauth2.googleapis.com/token").mock(
        return_value=httpx.Response(
            200,
            json={"access_token": "ya29.fakeAccessToken99999", "refresh_token": "1//fakeRefreshToken99999", "expires_in": 3600},
        )
    )
    respx.get("https://www.googleapis.com/youtube/v3/channels").mock(
        return_value=httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": "UC12345",
                        "snippet": {"title": "Desi Tech Shorts", "thumbnails": {"default": {"url": "https://example.com/a.jpg"}}},
                        "statistics": {"subscriberCount": "1500", "videoCount": "40"},
                    }
                ]
            },
        )
    )
    respx.get("https://www.googleapis.com/drive/v3/about").mock(
        return_value=httpx.Response(200, json={"user": {"emailAddress": "creator@example.com"}})
    )

    cb = client.get(f"/api/connections/google/callback?code=authcode123&state={state}", follow_redirects=False)
    assert cb.status_code == 302
    assert "oauth=success" in cb.headers["location"]

    conns = client.get("/api/connections").json()["connections"]
    google = next(c for c in conns if c["provider"] == "google")
    assert google["status"] == "connected"
    assert google["account_label"] == "Desi Tech Shorts"
    assert "fakeRefreshToken" not in json.dumps(google)
    assert client_secret not in json.dumps(google)


# ---------------------------------------------------------------------------
# 4. Duplicate Prevention & Demo Mode Isolation
# ---------------------------------------------------------------------------
def test_duplicate_source_prevention_and_demo_block(isolated_app):
    client, _ = isolated_app
    _setup_and_login(client)

    # First URL add (missing rights must fail)
    no_rights = client.post("/api/sources/urls", json={"urls_text": "https://youtube.com/watch?v=dQw4w9WgXcQ", "rights_confirmed": False})
    assert no_rights.status_code == 400

    add1 = client.post("/api/sources/urls", json={"urls_text": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "rights_confirmed": True})
    assert len(add1.json()["added"]) == 1

    # Same video via short youtu.be link -> duplicate skipped!
    add2 = client.post("/api/sources/urls", json={"urls_text": "https://youtu.be/dQw4w9WgXcQ", "rights_confirmed": True})
    assert len(add2.json()["added"]) == 0
    assert len(add2.json()["duplicates"]) == 1

    # DEMO clip MUST be blocked from YouTube upload
    clips = client.get("/api/clips").json()["clips"]
    demo_clip = next(c for c in clips if c["is_demo"])
    approve_demo = client.post(f"/api/clips/{demo_clip['id']}/approve")
    assert approve_demo.status_code == 403


# ---------------------------------------------------------------------------
# 5. Scheduler IST Time Logic & Quota Guards
# ---------------------------------------------------------------------------
def test_scheduler_ist_and_quota_guard(isolated_app):
    from app.database import get_session_factory
    from app.services.quota import add_gpu_minutes, check_gpu_budget, check_yt_upload_quota, record_yt_upload_usage
    from app.services.scheduler import compute_next_run_ist
    from app.services.settings_service import get_or_create_app_settings

    db = get_session_factory()()
    try:
        st = get_or_create_app_settings(db)
        st.daily_run_enabled = True
        st.daily_run_time_ist = "14:00"
        st.weekly_gpu_budget_min = 120
        db.commit()

        # 05:00 UTC = 10:30 IST -> next run should be TODAY 14:00 IST
        now_morning = datetime(2026, 12, 29, 5, 0, tzinfo=timezone.utc)
        nxt = compute_next_run_ist(st, now_utc=now_morning)
        assert nxt["enabled"] is True
        assert "Aaj" in nxt["next_run_label"]

        # 10:00 UTC = 15:30 IST -> next run should be TOMORROW 14:00 IST
        now_afternoon = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
        nxt2 = compute_next_run_ist(st, now_utc=now_afternoon)
        assert "Kal" in nxt2["next_run_label"]

        # Reset GPU minutes from demo seed via a separate week date
        future = datetime(2027, 2, 10, 10, 0, tzinfo=timezone.utc)
        ok, _, _ = check_gpu_budget(db, 60, now_utc=future)
        assert ok is True
        add_gpu_minutes(db, 90.0, now_utc=future)
        ok2, msg2, _ = check_gpu_budget(db, 60, now_utc=future)
        assert ok2 is False
        assert "limit" in msg2.lower()

        # YouTube daily upload quota guard (100/day PT)
        record_yt_upload_usage(db, uploads=100, now_utc=future)
        yt_ok, yt_msg, _ = check_yt_upload_quota(db, now_utc=future)
        assert yt_ok is False
        assert "100" in yt_msg
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 6. Upload Mode Logic & Thumbnail-After-Processing
# ---------------------------------------------------------------------------
@respx.mock
@pytest.mark.asyncio
async def test_upload_modes_and_thumbnail_after_processing(isolated_app):
    from app.database import get_session_factory
    from app.models import Clip, Connection
    from app.security import encrypt_json
    from app.services.settings_service import get_or_create_app_settings
    from app.services.youtube import poll_and_apply_thumbnail, resolve_upload_privacy, should_auto_upload

    client, data_dir = isolated_app
    _setup_and_login(client)
    db = get_session_factory()()
    try:
        st = get_or_create_app_settings(db)
        st.upload_mode = "private_approve"
        assert resolve_upload_privacy(st) == ("private", "")

        st.upload_mode = "auto_public"
        assert resolve_upload_privacy(st) == ("public", "")

        st.upload_mode = "auto_unlisted"
        assert resolve_upload_privacy(st) == ("unlisted", "")

        st.upload_mode = "scheduled"
        st.scheduled_publish_time_ist = "18:30"
        priv, pub_at = resolve_upload_privacy(st)
        assert priv == "private" and pub_at.endswith("Z")

        # Save connected google token
        gconn = Connection(
            provider="google",
            status="connected",
            encrypted_payload=encrypt_json(
                {
                    "client_id": "cid",
                    "client_secret": "csec",
                    "access_token": "ya29.validtoken",
                    "refresh_token": "1//refresh",
                    "token_expiry": "2030-01-01T00:00:00+00:00",
                }
            ),
        )
        db.add(gconn)

        thumb_file = data_dir / "t.jpg"
        thumb_file.write_bytes(b"\xff\xd8\xff\xe0dummyjpg")

        live_clip = Clip(
            content_hash="livehash001",
            title="Live Test Short #shorts",
            thumbnail_path=str(thumb_file),
            status="processing_yt",
            youtube_video_id="YTVID123456",
            is_demo=False,
        )
        db.add(live_clip)
        db.commit()
        db.refresh(live_clip)

        st.upload_mode = "private_approve"
        assert should_auto_upload(st, live_clip) is False
        st.upload_mode = "auto_public"
        assert should_auto_upload(st, live_clip) is True

        # While processingDetails == "processing", thumbnails.set MUST NOT be called!
        thumb_route = respx.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set").mock(
            return_value=httpx.Response(200, json={})
        )
        respx.get("https://www.googleapis.com/youtube/v3/videos").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"processingDetails": {"processingStatus": "processing"}}]},
            )
        )
        r1 = await poll_and_apply_thumbnail(db, live_clip)
        assert r1["status"] == "processing_yt"
        assert thumb_route.called is False

        # Once succeeded, thumbnails.set IS called; simulate 403 unverified phone warning!
        respx.get("https://www.googleapis.com/youtube/v3/videos").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"processingDetails": {"processingStatus": "succeeded"}}]},
            )
        )
        thumb_route.mock(return_value=httpx.Response(403, json={"error": {"message": "forbidden"}}))
        r2 = await poll_and_apply_thumbnail(db, live_clip)
        assert r2["status"] == "completed"
        assert r2["thumbnail_applied"] is False
        assert "phone-verified" in r2["warning"].lower()
        assert thumb_route.called is True
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 7. Kaggle Pipeline Core (Local Fallback, Resume/Checkpoint, Metadata, ASS)
# ---------------------------------------------------------------------------
def test_kaggle_pipeline_core_fallback_and_resume(tmp_path: Path):
    from backend.app.services.kaggle_orchestrator import build_kernel_metadata
    from kaggle_engine.pipeline_core import (
        TranscriptSegment,
        build_candidate_windows,
        generate_ass_subtitles,
        score_and_generate_metadata,
        should_skip_completed,
    )

    meta = build_kernel_metadata("myuser", "myuser/yt-shorts-autopilot-job-config")
    assert meta["is_private"] is True
    assert meta["enable_gpu"] is True
    assert meta["machine_shape"] == "NvidiaTeslaT4"

    segs = [
        TranscriptSegment(0.0, 12.0, "Stop! Ye secret trick 90 percent creators nahi jaante."),
        TranscriptSegment(12.0, 28.0, "Free AI tools se aap roz 2 ghante bacha sakte ho kaise?"),
        TranscriptSegment(28.0, 46.0, "Step one apna hook strong rakho aur captions bold yellow lagao."),
    ]
    cands = build_candidate_windows(segs, min_sec=20.0, max_sec=50.0)
    assert len(cands) >= 1

    # No API keys -> local scoring & Hinglish metadata fallback MUST work cleanly
    ranked = score_and_generate_metadata(cands, source_title="Productivity Video", language="hinglish")
    assert ranked[0].viral_score >= 50
    assert "#shorts" in ranked[0].title.lower()
    assert len(ranked[0].hashtags) >= 3
    assert ranked[0].hook_text

    # Resume check skips already-completed clips
    assert should_skip_completed("abc123", {"abc123", "xyz789"}) is True
    assert should_skip_completed("new999", {"abc123", "xyz789"}) is False

    # ASS subtitle generation
    ass_path = generate_ass_subtitles(segs, 0.0, ranked[0].hook_text, tmp_path / "test.ass", style="bold_yellow")
    content = ass_path.read_text(encoding="utf-8")
    assert "Dialogue: 2,0:00:00.00,0:00:03.20,Hook" in content
    assert "Caption" in content
