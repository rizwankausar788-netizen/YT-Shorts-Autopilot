"""Demo Mode data and sample media generator.

Creates clearly labelled DEMO queue items, ready Shorts (with real 9:16 PNG
thumbnails and optional small valid MP4 preview clips), upload history, and logs
so a non-technical user can explore the entire app with zero API tokens.
Every demo record carries is_demo=True and is hard-blocked from live uploads.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Clip, PipelineRun, SourceItem
from app.services.dedupe import compute_clip_hash, compute_source_hash
from app.services.logging_service import record_log
from app.services.quota import add_gpu_minutes, get_quota_snapshot

_DEMO_SPECS = [
    {
        "key": "demo_clip_1",
        "source_title": "DEMO: Subah 5 Baje Uthne Ke 5 Science Tricks (Full Podcast)",
        "source_url": "https://www.youtube.com/watch?v=DEMO0000001",
        "title": "DEMO: Subah 5 baje uthna mushkil hai? Ye 1 trick try karo! #shorts",
        "hook_text": "ALARM SNOOZE BAND KARO!",
        "description": "DEMO preview Short — Ye sirf UI explore karne ke liye sample clip hai. Original live video nahi hai.",
        "hashtags": ["#shorts", "#hinglish", "#productivity", "#demo", "#morningroutine"],
        "pinned_comment": "Aap roz kitne baje uthte ho? Comment me batao! (DEMO)",
        "duration_sec": 38.0,
        "start_sec": 124.0,
        "end_sec": 162.0,
        "viral_score": 92,
        "score_reason": "Strong hook question + clear actionable tip + fast pacing.",
        "status": "ready",
        "bg_top": (15, 23, 42),
        "bg_bottom": (190, 24, 93),
        "accent": (250, 204, 21),
    },
    {
        "key": "demo_clip_2",
        "source_title": "DEMO: Freelancing Se Pehla ₹50,000 Kaise Kamayein",
        "source_url": "https://www.youtube.com/watch?v=DEMO0000002",
        "title": "DEMO: Beginners ki sabse badi Freelancing galti! #shorts",
        "hook_text": "YE GALTI MAT KARNA!",
        "description": "DEMO preview Short — Real account connect karne ke baad aapke apne videos se aise Shorts banenge.",
        "hashtags": ["#shorts", "#freelancing", "#earning", "#india", "#demo"],
        "pinned_comment": "Kaunsi skill seekh rahe ho? Niche likho! (DEMO)",
        "duration_sec": 44.0,
        "start_sec": 310.0,
        "end_sec": 354.0,
        "viral_score": 88,
        "score_reason": "Relatable Indian career hook + high curiosity gap.",
        "status": "ready",
        "bg_top": (17, 24, 39),
        "bg_bottom": (6, 95, 70),
        "accent": (52, 211, 153),
    },
    {
        "key": "demo_clip_3",
        "source_title": "DEMO: AI Tools Se Time Bachane Ka Real Tarika",
        "source_url": "https://www.youtube.com/watch?v=DEMO0000003",
        "title": "DEMO: 3 Free AI tools jo roz 2 ghante bachate hain! #shorts",
        "hook_text": "3 FREE AI TOOLS",
        "description": "DEMO sample Short — Uploaded history preview dikhane ke liye. YouTube par upload nahi hua hai.",
        "hashtags": ["#shorts", "#aitools", "#techindia", "#hindi", "#demo"],
        "pinned_comment": "Part 2 chahiye toh 'AI' comment karo! (DEMO)",
        "duration_sec": 31.0,
        "start_sec": 85.0,
        "end_sec": 116.0,
        "viral_score": 95,
        "score_reason": "Listicle format + concrete time saving promise.",
        "status": "completed",
        "youtube_video_id": "DEMO_YT_001",
        "youtube_url": "",
        "thumbnail_applied": True,
        "upload_mode_used": "private_approve",
        "bg_top": (23, 15, 58),
        "bg_bottom": (37, 99, 235),
        "accent": (253, 224, 71),
    },
]


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def generate_demo_thumbnail(
    out_path: Path,
    hook_text: str,
    title: str,
    bg_top: tuple[int, int, int],
    bg_bottom: tuple[int, int, int],
    accent: tuple[int, int, int],
    size: tuple[int, int] = (540, 960),
) -> Path:
    """Create a crisp 9:16 vertical gradient thumbnail with bold readable text and DEMO ribbon."""
    w, h = size
    img = Image.new("RGB", (w, h), bg_top)
    draw = ImageDraw.Draw(img)

    for y in range(h):
        t = y / max(1, h - 1)
        r = int(bg_top[0] + (bg_bottom[0] - bg_top[0]) * t)
        g = int(bg_top[1] + (bg_bottom[1] - bg_top[1]) * t)
        b = int(bg_top[2] + (bg_bottom[2] - bg_top[2]) * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    # Subtle decorative circles
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.ellipse((-90, 120, 260, 470), fill=(*accent, 35))
    od.ellipse((w - 220, h - 380, w + 110, h - 50), fill=(255, 255, 255, 25))
    od.rounded_rectangle((36, 170, w - 36, h - 170), radius=36, outline=(255, 255, 255, 50), width=3)
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(img)

    # Clean bottom DEMO watermark pill (leaves top corners free for UI overlay badges)
    badge_font = _load_font(20, bold=True)
    draw.rounded_rectangle((w // 2 - 115, h - 134, w // 2 + 115, h - 94), radius=20, fill=(225, 29, 72))
    d_txt = "DEMO SAMPLE • 9:16"
    db = draw.textbbox((0, 0), d_txt, font=badge_font)
    draw.text(((w - (db[2] - db[0])) / 2, h - 126), d_txt, fill=(255, 255, 255), font=badge_font)

    # Big hook box in center
    hook_font = _load_font(52, bold=True)
    hook_lines = textwrap.wrap(hook_text.upper(), width=12)
    line_h = 62
    total_h = len(hook_lines) * line_h
    start_y = int(h * 0.37 - total_h / 2)
    draw.rounded_rectangle((46, start_y - 26, w - 46, start_y + total_h + 26), radius=24, fill=(0, 0, 0))
    for i, line in enumerate(hook_lines):
        bbox = draw.textbbox((0, 0), line, font=hook_font)
        tw = bbox[2] - bbox[0]
        draw.text(((w - tw) / 2, start_y + i * line_h), line, fill=accent, font=hook_font)

    # Clean caption preview near bottom
    cap_font = _load_font(28, bold=True)
    clean_title = title.replace("DEMO:", "").strip()
    cap_lines = textwrap.wrap(clean_title, width=22)[:3]
    cy = int(h * 0.67)
    for line in cap_lines:
        bbox = draw.textbbox((0, 0), line, font=cap_font)
        tw = bbox[2] - bbox[0]
        draw.text(((w - tw) / 2 + 2, cy + 2), line, fill=(0, 0, 0), font=cap_font)
        draw.text(((w - tw) / 2, cy), line, fill=(255, 255, 255), font=cap_font)
        cy += 40

    # Bottom footer
    foot_font = _load_font(20, bold=False)
    foot = "YT Shorts Autopilot • Sample Preview"
    fb = draw.textbbox((0, 0), foot, font=foot_font)
    draw.text(((w - (fb[2] - fb[0])) / 2, h - 78), foot, fill=(226, 232, 240), font=foot_font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG", optimize=True)
    return out_path


def generate_demo_mp4(thumb_path: Path, out_mp4: Path, duration_sec: int = 6) -> bool:
    """Create a tiny valid playable 9:16 H.264 MP4 from the demo thumbnail using ffmpeg."""
    if not shutil.which("ffmpeg"):
        return False
    if out_mp4.exists() and out_mp4.stat().st_size > 10_000:
        return True
    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-i",
            str(thumb_path),
            "-f",
            "lavfi",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-t",
            str(duration_sec),
            "-vf",
            "scale=540:960,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-tune",
            "stillimage",
            "-crf",
            "28",
            "-c:a",
            "aac",
            "-b:a",
            "64k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
        return res.returncode == 0 and out_mp4.exists()
    except Exception:
        return False


def seed_demo_data(db: Session, *, force_media: bool = False) -> dict:
    """Idempotently seed demo queue, ready clips, run history, and sample GPU usage."""
    cfg = get_settings()
    demo_dir = cfg.demo_media_dir
    demo_dir.mkdir(parents=True, exist_ok=True)

    existing_demo = db.query(Clip).filter(Clip.is_demo.is_(True)).count()
    created_sources = 0
    created_clips = 0

    # Create a sample demo pipeline run if none exist
    demo_run = db.query(PipelineRun).filter(PipelineRun.is_demo.is_(True)).first()
    if demo_run is None:
        now = datetime.now(timezone.utc)
        demo_run = PipelineRun(
            trigger_type="scheduled",
            status="completed",
            started_at=now - timedelta(hours=3, minutes=28),
            ended_at=now - timedelta(hours=3),
            duration_limit_min=60,
            gpu_minutes_used=28.0,
            clips_created=3,
            clips_skipped_resume=0,
            kaggle_kernel_slug="demo-user/yt-shorts-autopilot",
            kaggle_status="DEMO_COMPLETE",
            summary_hinglish="DEMO Run poora hua: 3 sample Shorts banaye gaye (2 approval ke liye ready, 1 sample history me).",
            is_demo=True,
        )
        db.add(demo_run)
        db.commit()
        db.refresh(demo_run)

    for idx, spec in enumerate(_DEMO_SPECS):
        src_hash = compute_source_hash("url", spec["source_url"])
        source = db.query(SourceItem).filter(SourceItem.canonical_hash == src_hash).first()
        if source is None:
            source = SourceItem(
                source_type="url",
                source_ref=spec["source_url"],
                canonical_hash=src_hash,
                title=spec["source_title"],
                status="done" if idx < 3 else "waiting",
                rights_confirmed=True,
                is_demo=True,
            )
            db.add(source)
            db.commit()
            db.refresh(source)
            created_sources += 1

        thumb_path = demo_dir / f"{spec['key']}.png"
        mp4_path = demo_dir / f"{spec['key']}.mp4"
        if force_media or not thumb_path.exists():
            generate_demo_thumbnail(
                thumb_path,
                spec["hook_text"],
                spec["title"],
                spec["bg_top"],
                spec["bg_bottom"],
                spec["accent"],
            )
        has_mp4 = generate_demo_mp4(thumb_path, mp4_path, duration_sec=6)

        c_hash = compute_clip_hash(src_hash, spec["start_sec"], spec["end_sec"])
        clip = db.query(Clip).filter(Clip.content_hash == c_hash).first()
        if clip is None:
            clip = Clip(
                source_id=source.id,
                run_id=demo_run.id,
                content_hash=c_hash,
                title=spec["title"],
                description=spec["description"],
                hashtags_json=json.dumps(spec["hashtags"]),
                pinned_comment=spec["pinned_comment"],
                hook_text=spec["hook_text"],
                start_sec=spec["start_sec"],
                end_sec=spec["end_sec"],
                duration_sec=spec["duration_sec"],
                viral_score=spec["viral_score"],
                score_reason=spec["score_reason"],
                video_path=str(mp4_path) if has_mp4 else "",
                thumbnail_path=str(thumb_path),
                status=spec["status"],
                youtube_video_id=spec.get("youtube_video_id", ""),
                youtube_url=spec.get("youtube_url", ""),
                thumbnail_applied=spec.get("thumbnail_applied", False),
                upload_mode_used=spec.get("upload_mode_used", ""),
                is_demo=True,
            )
            db.add(clip)
            db.commit()
            created_clips += 1

    # Add one waiting demo source so the Queue looks realistic
    waiting_url = "https://www.youtube.com/watch?v=DEMO0000004"
    waiting_hash = compute_source_hash("url", waiting_url)
    if db.query(SourceItem).filter(SourceItem.canonical_hash == waiting_hash).first() is None:
        db.add(
            SourceItem(
                source_type="url",
                source_ref=waiting_url,
                canonical_hash=waiting_hash,
                title="DEMO: Budget Smartphone Camera Test 2026 (Queue me waiting)",
                status="waiting",
                rights_confirmed=True,
                is_demo=True,
            )
        )
        db.commit()
        created_sources += 1

    # Give a realistic initial demo GPU reading only when fresh
    snap = get_quota_snapshot(db)
    if existing_demo == 0 and snap["gpu_minutes_used"] == 0:
        add_gpu_minutes(db, 28.0)

    if created_sources or created_clips:
        record_log(
            db,
            "app",
            f"DEMO Mode load hua: {created_sources} sample sources aur {created_clips} sample Shorts ready hain. Ye kabhi YouTube par upload nahi honge.",
        )

    return {"created_sources": created_sources, "created_clips": created_clips}


def clear_demo_data(db: Session) -> dict:
    clips_deleted = db.query(Clip).filter(Clip.is_demo.is_(True)).delete(synchronize_session=False)
    sources_deleted = db.query(SourceItem).filter(SourceItem.is_demo.is_(True)).delete(synchronize_session=False)
    runs_deleted = db.query(PipelineRun).filter(PipelineRun.is_demo.is_(True)).delete(synchronize_session=False)
    db.commit()
    record_log(db, "app", "Saara DEMO data hata diya gaya hai.")
    return {
        "clips_deleted": clips_deleted,
        "sources_deleted": sources_deleted,
        "runs_deleted": runs_deleted,
    }
