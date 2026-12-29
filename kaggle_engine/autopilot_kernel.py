"""Kaggle GPU Script-Kernel Entry Point for YT Shorts Autopilot.

This script is pushed automatically by the backend via the official Kaggle API
(`kaggle kernels push`) with GPU enabled and `is_private: true`.
The user never opens or edits this script manually.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

# Ensure sibling pipeline_core is importable when bundled or executed in Kaggle working dir
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from pipeline_core import (  # noqa: E402
    TranscriptSegment,
    build_candidate_windows,
    check_deadline,
    compute_clip_hash,
    generate_ass_subtitles,
    generate_short_thumbnail,
    render_vertical_short,
    score_and_generate_metadata,
    should_skip_completed,
    upload_file_to_drive,
)

OUTPUT_DIR = Path("/kaggle/working/autopilot_output") if Path("/kaggle/working").exists() else Path("./autopilot_output")
MANIFEST_PATH = OUTPUT_DIR / "manifest.json"


def _find_job_config() -> dict:
    # Looks for mounted private Kaggle input dataset first, then local fallback
    for base in (Path("/kaggle/input"), SCRIPT_DIR, Path(".")):
        if not base.exists():
            continue
        for match in base.rglob("job_config.json"):
            return json.loads(match.read_text(encoding="utf-8"))
    raise FileNotFoundError("job_config.json not found in /kaggle/input or working directory.")


def _ensure_runtime_packages() -> None:
    """Install lightweight runtime deps on Kaggle if missing."""
    try:
        import faster_whisper  # noqa: F401
    except Exception:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "faster-whisper", "yt-dlp"], check=False)


def _download_source(src: dict, dest_dir: Path, google_access_token: str = "") -> Path | None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    stype = src.get("source_type", "url")
    sref = src.get("source_ref", "")
    out_file = dest_dir / f"src_{src['id']}.mp4"

    if stype == "drive" and google_access_token:
        with httpx.stream(
            "GET",
            f"https://www.googleapis.com/drive/v3/files/{sref}",
            params={"alt": "media"},
            headers={"Authorization": f"Bearer {google_access_token}"},
            timeout=300.0,
        ) as resp:
            if resp.status_code == 200:
                with open(out_file, "wb") as f:
                    for chunk in resp.iter_bytes(1024 * 256):
                        f.write(chunk)
                return out_file if out_file.exists() else None
        return None

    if stype == "url":
        # User confirmed rights before queuing. Download standard MP4 stream using yt-dlp.
        res = subprocess.run(
            [
                sys.executable,
                "-m",
                "yt_dlp",
                "-f",
                "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
                "--merge-output-format",
                "mp4",
                "-o",
                str(out_file),
                sref,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=600,
        )
        return out_file if res.returncode == 0 and out_file.exists() else None

    return None


def _transcribe_with_faster_whisper(video_path: Path, language: str = "hinglish") -> list[TranscriptSegment]:
    from faster_whisper import WhisperModel

    device = "cuda" if os.path.exists("/dev/nvidia0") else "cpu"
    compute_type = "float16" if device == "cuda" else "int8"
    model = WhisperModel("small", device=device, compute_type=compute_type)
    whisper_lang = None if language == "hinglish" else ("hi" if language == "hindi" else "en")
    raw_segments, _info = model.transcribe(str(video_path), language=whisper_lang, vad_filter=True)
    return [TranscriptSegment(start=float(s.start), end=float(s.end), text=s.text.strip()) for s in raw_segments if s.text.strip()]


def _write_manifest(manifest: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    start_ts = time.monotonic()
    cfg = _find_job_config()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    duration_limit_min = int(cfg.get("duration_limit_min", 60))
    max_shorts = int(cfg.get("max_shorts_per_day", 3))
    clip_min_sec = float(cfg.get("clip_min_sec", 25))
    clip_max_sec = float(cfg.get("clip_max_sec", 55))
    caption_style = str(cfg.get("caption_style", "bold_yellow"))
    language = str(cfg.get("language", "hinglish"))
    completed_hashes = set(cfg.get("completed_clip_hashes") or [])

    runtime_secrets = cfg.get("runtime_secrets") or {}
    groq_key = runtime_secrets.get("groq_api_key", "")
    groq_model = cfg.get("groq_model", "openai/gpt-oss-120b")
    gemini_key = runtime_secrets.get("gemini_api_key", "")
    gemini_model = cfg.get("gemini_model", "gemini-3.5-flash-lite")
    google_token = runtime_secrets.get("google_access_token", "")
    drive_out_id = cfg.get("drive_output_folder_id", "")

    manifest: dict = {
        "run_id": cfg.get("run_id"),
        "status": "running",
        "clips": [],
        "skipped_resume": 0,
        "completed_source_ids": [],
        "failed_sources": [],
        "timed_out": False,
        "gpu_minutes_used": 0.0,
    }
    _write_manifest(manifest)

    _ensure_runtime_packages()

    sources = cfg.get("sources") or []
    work_dir = OUTPUT_DIR / "work"
    produced = 0

    for src in sources:
        if produced >= max_shorts:
            break
        if not check_deadline(start_ts, duration_limit_min, safety_buffer_min=5):
            manifest["timed_out"] = True
            break

        src_id = src["id"]
        src_hash = src["canonical_hash"]
        video_file = _download_source(src, work_dir, google_access_token=google_token)
        if not video_file:
            manifest["failed_sources"].append({"source_id": src_id, "reason": "Source video download nahi ho saka."})
            _write_manifest(manifest)
            continue

        try:
            segments = _transcribe_with_faster_whisper(video_file, language=language)
        except Exception as exc:
            manifest["failed_sources"].append({"source_id": src_id, "reason": f"Transcription error: {exc}"})
            _write_manifest(manifest)
            continue

        candidates = build_candidate_windows(segments, min_sec=clip_min_sec, max_sec=clip_max_sec)
        ranked = score_and_generate_metadata(
            candidates,
            source_title=src.get("title", ""),
            language=language,
            groq_api_key=groq_key,
            groq_model=groq_model,
            gemini_api_key=gemini_key,
            gemini_model=gemini_model,
            provider_order=cfg.get("ai_provider_order", "groq,gemini,local"),
        )

        for cand in ranked:
            if produced >= max_shorts:
                break
            if not check_deadline(start_ts, duration_limit_min, safety_buffer_min=5):
                manifest["timed_out"] = True
                break

            c_hash = compute_clip_hash(src_hash, cand.start_sec, cand.end_sec)
            if should_skip_completed(c_hash, completed_hashes):
                manifest["skipped_resume"] += 1
                continue

            clip_prefix = f"clip_{src_id}_{c_hash[:10]}"
            ass_path = OUTPUT_DIR / f"{clip_prefix}.ass"
            mp4_path = OUTPUT_DIR / f"{clip_prefix}.mp4"
            thumb_path = OUTPUT_DIR / f"{clip_prefix}.jpg"
            meta_path = OUTPUT_DIR / f"{clip_prefix}.json"

            generate_ass_subtitles(cand.segments, cand.start_sec, cand.hook_text, ass_path, style=caption_style)
            ok = render_vertical_short(video_file, mp4_path, cand.start_sec, cand.end_sec, ass_path=ass_path)
            if not ok:
                continue

            generate_short_thumbnail(mp4_path, thumb_path, cand.hook_text, cand.title)

            clip_record = {
                "source_id": src_id,
                "content_hash": c_hash,
                "title": cand.title,
                "description": cand.description,
                "hashtags": cand.hashtags,
                "pinned_comment": cand.pinned_comment,
                "hook_text": cand.hook_text,
                "start_sec": cand.start_sec,
                "end_sec": cand.end_sec,
                "duration_sec": round(cand.end_sec - cand.start_sec, 1),
                "viral_score": cand.viral_score,
                "score_reason": cand.score_reason,
                "video_file": mp4_path.name,
                "thumbnail_file": thumb_path.name,
                "drive_video_id": "",
                "drive_thumb_id": "",
                "drive_meta_id": "",
            }
            meta_path.write_text(json.dumps(clip_record, indent=2, ensure_ascii=False), encoding="utf-8")

            # Immediately back up each finished clip to Google Drive Output folder
            if google_token and drive_out_id:
                clip_record["drive_video_id"] = upload_file_to_drive(google_token, mp4_path, drive_out_id, "video/mp4")
                clip_record["drive_thumb_id"] = upload_file_to_drive(google_token, thumb_path, drive_out_id, "image/jpeg")
                clip_record["drive_meta_id"] = upload_file_to_drive(google_token, meta_path, drive_out_id, "application/json")

            manifest["clips"].append(clip_record)
            completed_hashes.add(c_hash)
            produced += 1
            manifest["gpu_minutes_used"] = round((time.monotonic() - start_ts) / 60.0, 2)
            _write_manifest(manifest)

        if not manifest["timed_out"]:
            manifest["completed_source_ids"].append(src_id)
            _write_manifest(manifest)

    manifest["gpu_minutes_used"] = round((time.monotonic() - start_ts) / 60.0, 2)
    manifest["status"] = "timed_out" if manifest["timed_out"] else "completed"
    _write_manifest(manifest)


if __name__ == "__main__":
    main()
