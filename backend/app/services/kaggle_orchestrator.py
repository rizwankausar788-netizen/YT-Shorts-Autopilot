"""Backend orchestrator for pushing, polling, stopping, and syncing Kaggle GPU runs.

Uses the official Kaggle CLI/API only (zero unofficial automation or browser bots).
Always sets is_private=true and machine_shape='NvidiaTeslaT4' with a hard timeout budget.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Clip, Connection, PipelineRun, SourceItem
from app.security import redact_secrets
from app.services.connections import get_decrypted_payload, get_valid_google_access_token
from app.services.logging_service import record_log
from app.services.quota import add_gpu_minutes, check_gpu_budget
from app.services.settings_service import get_or_create_app_settings
from app.services.youtube import should_auto_upload, upload_clip_to_youtube

KERNEL_SLUG_NAME = "yt-shorts-autopilot-engine"
CONFIG_DATASET_SLUG = "yt-shorts-autopilot-job-config"


def build_kernel_metadata(kaggle_username: str, dataset_ref: str) -> dict[str, Any]:
    """Build official Kaggle kernel-metadata.json (private GPU T4 script kernel)."""
    return {
        "id": f"{kaggle_username}/{KERNEL_SLUG_NAME}",
        "title": "YT Shorts Autopilot Engine",
        "code_file": "autopilot_kernel.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": True,
        "machine_shape": "NvidiaTeslaT4",
        "enable_tpu": False,
        "enable_internet": True,
        "dataset_sources": [dataset_ref] if dataset_ref else [],
        "competition_sources": [],
        "kernel_sources": [],
    }


def _build_kaggle_env(username: str, token: str) -> dict[str, str]:
    env = os.environ.copy()
    env["KAGGLE_USERNAME"] = username
    if token.startswith("KGAT_"):
        env["KAGGLE_API_TOKEN"] = token
        env.pop("KAGGLE_KEY", None)
    else:
        env["KAGGLE_KEY"] = token
    return env


def _scrub_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


def _ensure_cli_available() -> str | None:
    return shutil.which("kaggle")


async def _collect_job_payload(db: Session, run: PipelineRun, sources: list[SourceItem]) -> dict[str, Any]:
    app_settings = get_or_create_app_settings(db)
    completed_hashes = [
        c.content_hash for c in db.query(Clip.content_hash).filter(Clip.is_demo.is_(False)).all()
    ]
    groq_payload = get_decrypted_payload(db, "groq")
    gemini_payload = get_decrypted_payload(db, "gemini")
    groq_conn = db.query(Connection).filter(Connection.provider == "groq").first()
    gemini_conn = db.query(Connection).filter(Connection.provider == "gemini").first()

    google_access_token = ""
    try:
        google_access_token = await get_valid_google_access_token(db)
    except Exception:
        google_access_token = ""

    return {
        "run_id": run.id,
        "duration_limit_min": run.duration_limit_min,
        "max_shorts_per_day": app_settings.max_shorts_per_day,
        "clip_min_sec": app_settings.clip_min_sec,
        "clip_max_sec": app_settings.clip_max_sec,
        "caption_style": app_settings.caption_style,
        "language": app_settings.language,
        "ai_provider_order": app_settings.ai_provider_order,
        "groq_model": (groq_conn.selected_model if groq_conn and groq_conn.selected_model else get_settings().default_groq_model),
        "gemini_model": (gemini_conn.selected_model if gemini_conn and gemini_conn.selected_model else get_settings().default_gemini_model),
        "drive_output_folder_id": app_settings.drive_output_folder_id,
        "completed_clip_hashes": completed_hashes,
        "sources": [
            {
                "id": s.id,
                "source_type": s.source_type,
                "source_ref": s.source_ref,
                "canonical_hash": s.canonical_hash,
                "title": s.title,
            }
            for s in sources
            if s.source_type in ("url", "drive")
        ],
        "runtime_secrets": {
            "groq_api_key": groq_payload.get("api_key", ""),
            "gemini_api_key": gemini_payload.get("api_key", ""),
            "google_access_token": google_access_token,
        },
    }


def _stage_kernel_bundle(stage_dir: Path, kaggle_username: str, job_payload: dict[str, Any]) -> tuple[Path, Path]:
    cfg = get_settings()
    _scrub_dir(stage_dir)
    ds_dir = stage_dir / "dataset"
    kn_dir = stage_dir / "kernel"
    ds_dir.mkdir(parents=True, exist_ok=True)
    kn_dir.mkdir(parents=True, exist_ok=True)

    dataset_ref = f"{kaggle_username}/{CONFIG_DATASET_SLUG}"
    ds_meta = {
        "title": "YT Shorts Autopilot Job Config",
        "id": dataset_ref,
        "licenses": [{"name": "other"}],
    }
    (ds_dir / "dataset-metadata.json").write_text(json.dumps(ds_meta, indent=2), encoding="utf-8")
    (ds_dir / "job_config.json").write_text(json.dumps(job_payload, indent=2), encoding="utf-8")

    # Copy script kernel + helper core module cleanly
    shutil.copy2(cfg.kaggle_engine_dir / "autopilot_kernel.py", kn_dir / "autopilot_kernel.py")
    shutil.copy2(cfg.kaggle_engine_dir / "pipeline_core.py", kn_dir / "pipeline_core.py")
    kn_meta = build_kernel_metadata(kaggle_username, dataset_ref)
    (kn_dir / "kernel-metadata.json").write_text(json.dumps(kn_meta, indent=2), encoding="utf-8")
    return ds_dir, kn_dir


async def start_kaggle_run(db: Session, *, trigger_type: str = "manual") -> dict[str, Any]:
    """Validate connections, quota guard, pending queue, and launch a private Kaggle GPU run."""
    app_settings = get_or_create_app_settings(db)
    duration_min = int(app_settings.max_duration_min)

    # Check if already running
    active = db.query(PipelineRun).filter(PipelineRun.status.in_(["queued", "running"])).first()
    if active is not None:
        return {
            "ok": False,
            "message": f"Ek run (#{active.id}) pehle se chal raha hai. Naya run start karne se pehle uske complete hone ya Stop karne ka wait karein.",
            "run_id": active.id,
        }

    # Check weekly GPU quota guard
    ok_quota, quota_msg, snap = check_gpu_budget(db, duration_min)
    if not ok_quota:
        run = PipelineRun(
            trigger_type=trigger_type,
            status="blocked_quota",
            ended_at=datetime.now(timezone.utc),
            duration_limit_min=duration_min,
            summary_hinglish=quota_msg,
            is_demo=False,
        )
        db.add(run)
        db.commit()
        record_log(db, "quota", quota_msg, level="WARNING", run_id=run.id)
        return {"ok": False, "blocked_quota": True, "message": quota_msg, "quota": snap, "run_id": run.id}

    # Check Kaggle connection
    kaggle_conn = db.query(Connection).filter(Connection.provider == "kaggle").first()
    kaggle_creds = get_decrypted_payload(db, "kaggle")
    if not kaggle_conn or not kaggle_creds.get("username") or not kaggle_creds.get("token"):
        msg = "Kaggle connect nahi hai — Connect Accounts me jaakar token ya kaggle.json dalo."
        record_log(db, "kaggle", msg, level="WARNING")
        return {"ok": False, "message": msg}

    # Check pending non-demo sources
    pending_sources = (
        db.query(SourceItem)
        .filter(SourceItem.is_demo.is_(False), SourceItem.status.in_(["waiting", "failed"]))
        .order_by(SourceItem.created_at.asc())
        .limit(5)
        .all()
    )
    if not pending_sources:
        msg = "Queue me koi nayi video nahi hai. Pehle Source Queue me video add karein (DEMO videos run me include nahi hoti)."
        record_log(db, "scheduler", msg, level="WARNING")
        return {"ok": False, "message": msg}

    kaggle_username = kaggle_creds["username"]
    kaggle_token = kaggle_creds["token"]
    kernel_slug = f"{kaggle_username}/{KERNEL_SLUG_NAME}"

    run = PipelineRun(
        trigger_type=trigger_type,
        status="queued",
        duration_limit_min=duration_min,
        kaggle_kernel_slug=kernel_slug,
        kaggle_status="PREPARING",
        summary_hinglish=(
            f"Kaggle GPU run start ho raha hai ({duration_min} min hard limit, {len(pending_sources)} source videos)."
            + (f" Warning: {quota_msg}" if quota_msg else "")
        ),
        is_demo=False,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    stage_dir = get_settings().kaggle_stage_dir / f"run_{run.id}"
    kaggle_cli = _ensure_cli_available()

    try:
        job_payload = await _collect_job_payload(db, run, pending_sources)
        ds_dir, kn_dir = _stage_kernel_bundle(stage_dir, kaggle_username, job_payload)

        if not kaggle_cli:
            msg = (
                "Server par `kaggle` CLI package install nahi hai. "
                "Docker image ya `pip install kaggle` setup karein — run metadata ready karke safely roka gaya hai."
            )
            run.status = "failed"
            run.ended_at = datetime.now(timezone.utc)
            run.summary_hinglish = msg
            run.kaggle_status = "CLI_MISSING"
            db.commit()
            record_log(db, "kaggle", msg, level="ERROR", run_id=run.id)
            return {"ok": False, "message": msg, "run_id": run.id}

        env = _build_kaggle_env(kaggle_username, kaggle_token)
        # Push or version private helper config dataset
        ds_res = subprocess.run(
            [kaggle_cli, "datasets", "version", "-p", str(ds_dir), "-m", f"run-{run.id}", "-r", "zip"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=90,
        )
        if ds_res.returncode != 0:
            ds_create = subprocess.run(
                [kaggle_cli, "datasets", "create", "-p", str(ds_dir), "-r", "zip"],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=90,
            )
            if ds_create.returncode != 0:
                detail = redact_secrets((ds_create.stderr or ds_create.stdout).decode("utf-8", errors="replace")[:500])
                msg = "Kaggle par job config dataset push nahi ho saka. Token aur Kaggle phone verification check karein."
                run.status = "failed"
                run.ended_at = datetime.now(timezone.utc)
                run.summary_hinglish = msg
                run.error_detail = detail
                db.commit()
                record_log(db, "kaggle", msg, level="ERROR", detail=detail, run_id=run.id)
                return {"ok": False, "message": msg, "run_id": run.id}

        kn_res = subprocess.run(
            [kaggle_cli, "kernels", "push", "-p", str(kn_dir)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=90,
        )
        if kn_res.returncode != 0:
            detail = redact_secrets((kn_res.stderr or kn_res.stdout).decode("utf-8", errors="replace")[:500])
            msg = (
                "Kaggle kernel push fail hua. Check karein ki Kaggle account phone-verified hai "
                "(GPU + Internet ke liye zaroori) aur API token valid hai."
            )
            run.status = "failed"
            run.ended_at = datetime.now(timezone.utc)
            run.summary_hinglish = msg
            run.error_detail = detail
            db.commit()
            record_log(db, "kaggle", msg, level="ERROR", detail=detail, run_id=run.id)
            return {"ok": False, "message": msg, "run_id": run.id}

        for s in pending_sources:
            s.status = "processing"
        run.status = "running"
        run.kaggle_status = "RUNNING"
        run.summary_hinglish = f"Kaggle GPU par run #{run.id} chal raha hai ({duration_min} min hard limit). Phone band rakh sakte hain!"
        db.commit()
        record_log(db, "kaggle", run.summary_hinglish, run_id=run.id)
        return {"ok": True, "run_id": run.id, "kernel_slug": kernel_slug, "message": run.summary_hinglish}
    finally:
        # Never leave transient runtime tokens lying on disk
        _scrub_dir(stage_dir)


async def sync_kaggle_run(db: Session, run: PipelineRun) -> dict[str, Any]:
    """Poll Kaggle status and ingest manifest.json + rendered clips into DB."""
    if run.is_demo:
        return {"ok": True, "status": run.status, "message": "DEMO run already complete."}

    kaggle_creds = get_decrypted_payload(db, "kaggle")
    if not kaggle_creds.get("username") or not kaggle_creds.get("token"):
        return {"ok": False, "message": "Kaggle connect nahi hai."}

    kaggle_cli = _ensure_cli_available()
    uname = kaggle_creds["username"]
    tok = kaggle_creds["token"]
    slug = run.kaggle_kernel_slug or f"{uname}/{KERNEL_SLUG_NAME}"

    if not kaggle_cli:
        return {"ok": False, "message": "Kaggle CLI available nahi hai — server image check karein."}

    env = _build_kaggle_env(uname, tok)
    status_res = subprocess.run(
        [kaggle_cli, "kernels", "status", slug],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
    )
    out_txt = (status_res.stdout or status_res.stderr).decode("utf-8", errors="replace").strip()
    upper_out = out_txt.upper()

    if "COMPLETE" in upper_out:
        run.kaggle_status = "COMPLETE"
        out_dir = get_settings().kaggle_stage_dir / f"output_{run.id}"
        _scrub_dir(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [kaggle_cli, "kernels", "output", slug, "-p", str(out_dir)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=180,
        )
        summary = await ingest_run_manifest(db, run, out_dir)
        _scrub_dir(out_dir)
        return summary

    if "ERROR" in upper_out or "CANCEL" in upper_out:
        run.status = "failed"
        run.kaggle_status = "ERROR"
        run.ended_at = datetime.now(timezone.utc)
        elapsed_min = max(1.0, (run.ended_at - run.started_at.replace(tzinfo=timezone.utc)).total_seconds() / 60.0)
        run.gpu_minutes_used = round(min(elapsed_min, float(run.duration_limit_min)), 1)
        add_gpu_minutes(db, run.gpu_minutes_used)
        run.summary_hinglish = "Kaggle run error se ruk gaya. Logs dekhein aur Retry karein."
        run.error_detail = redact_secrets(out_txt[:400])
        db.commit()
        record_log(db, "kaggle", run.summary_hinglish, level="ERROR", detail=run.error_detail, run_id=run.id)
        return {"ok": False, "status": "failed", "message": run.summary_hinglish}

    run.kaggle_status = "RUNNING"
    db.commit()
    return {"ok": True, "status": run.status, "kaggle_status": out_txt[:120]}


async def ingest_run_manifest(db: Session, run: PipelineRun, output_dir: Path) -> dict[str, Any]:
    """Read manifest.json, move clips into permanent storage, prevent duplicates, and auto-upload if enabled."""
    manifest_candidates = list(output_dir.rglob("manifest.json"))
    if not manifest_candidates:
        run.status = "failed"
        run.ended_at = datetime.now(timezone.utc)
        run.summary_hinglish = "Kaggle run poora hua par manifest.json nahi mila. Logs check karein."
        db.commit()
        return {"ok": False, "message": run.summary_hinglish}

    manifest_path = manifest_candidates[0]
    base_dir = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    app_settings = get_or_create_app_settings(db)
    clips_dir = get_settings().clips_dir
    clips_dir.mkdir(parents=True, exist_ok=True)

    created = 0
    skipped = int(manifest.get("skipped_resume", 0))
    for item in manifest.get("clips") or []:
        c_hash = item.get("content_hash", "")
        if not c_hash or db.query(Clip).filter(Clip.content_hash == c_hash).first():
            skipped += 1
            continue

        vid_src = base_dir / item.get("video_file", "")
        thumb_src = base_dir / item.get("thumbnail_file", "")
        vid_dst = clips_dir / vid_src.name if vid_src.exists() else None
        thumb_dst = clips_dir / thumb_src.name if thumb_src.exists() else None
        if vid_dst:
            shutil.copy2(vid_src, vid_dst)
        if thumb_dst:
            shutil.copy2(thumb_src, thumb_dst)

        clip = Clip(
            source_id=item.get("source_id"),
            run_id=run.id,
            content_hash=c_hash,
            title=str(item.get("title", "YT Short"))[:195],
            description=str(item.get("description", "")),
            hashtags_json=json.dumps(item.get("hashtags") or []),
            pinned_comment=str(item.get("pinned_comment", "")),
            hook_text=str(item.get("hook_text", ""))[:155],
            start_sec=float(item.get("start_sec", 0)),
            end_sec=float(item.get("end_sec", 0)),
            duration_sec=float(item.get("duration_sec", 0)),
            viral_score=int(item.get("viral_score", 0)),
            score_reason=str(item.get("score_reason", "")),
            video_path=str(vid_dst) if vid_dst else "",
            thumbnail_path=str(thumb_dst) if thumb_dst else "",
            drive_video_id=str(item.get("drive_video_id", "")),
            drive_thumb_id=str(item.get("drive_thumb_id", "")),
            drive_meta_id=str(item.get("drive_meta_id", "")),
            ai_disclosure=bool(app_settings.default_ai_disclosure),
            made_for_kids=bool(app_settings.default_made_for_kids),
            status="ready",
            is_demo=False,
        )
        db.add(clip)
        db.commit()
        db.refresh(clip)
        created += 1

        if should_auto_upload(app_settings, clip):
            await upload_clip_to_youtube(db, clip)

    for sid in manifest.get("completed_source_ids") or []:
        src = db.get(SourceItem, sid)
        if src:
            src.status = "done"

    for fail in manifest.get("failed_sources") or []:
        src = db.get(SourceItem, fail.get("source_id"))
        if src:
            src.status = "failed"
            src.error_hinglish = str(fail.get("reason", "Source processing fail hui."))

    gpu_used = float(manifest.get("gpu_minutes_used") or 0.0)
    run.clips_created = created
    run.clips_skipped_resume = skipped
    run.gpu_minutes_used = gpu_used
    run.ended_at = datetime.now(timezone.utc)
    run.status = "timed_out" if manifest.get("timed_out") else "completed"
    run.summary_hinglish = (
        f"Run {run.status}: {created} naye Shorts ready"
        + (f", {skipped} duplicate/checkpoint clips skip kiye gaye" if skipped else "")
        + (". Baki queue agle run me resume hogi." if manifest.get("timed_out") else ".")
    )
    db.commit()
    if gpu_used > 0:
        add_gpu_minutes(db, gpu_used)
    record_log(db, "kaggle", run.summary_hinglish, run_id=run.id)
    return {"ok": True, "status": run.status, "clips_created": created, "clips_skipped": skipped}


def stop_pipeline_run(db: Session, run: PipelineRun) -> dict[str, Any]:
    """Mark a running job as stopped locally (note: Kaggle CLI does not expose hard cancel endpoint)."""
    if run.status not in ("queued", "running"):
        return {"ok": False, "message": "Ye run abhi active nahi hai."}
    now = datetime.now(timezone.utc)
    started = run.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    elapsed = max(0.0, round((now - started).total_seconds() / 60.0, 1))
    run.status = "stopped"
    run.ended_at = now
    run.gpu_minutes_used = min(elapsed, float(run.duration_limit_min))
    run.summary_hinglish = (
        "Run app me Stop kar diya gaya hai. Ready clips safe hain; "
        "agar Kaggle session abhi bhi chal raha ho to Kaggle website se bhi Cancel kar sakte hain."
    )
    db.commit()
    if elapsed > 0 and not run.is_demo:
        add_gpu_minutes(db, run.gpu_minutes_used)
    record_log(db, "kaggle", run.summary_hinglish, level="WARNING", run_id=run.id)
    return {"ok": True, "message": run.summary_hinglish, "run_id": run.id}
