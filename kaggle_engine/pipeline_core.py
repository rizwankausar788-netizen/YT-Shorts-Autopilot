"""Modular clipping, viral scoring, ASS captioning, ffmpeg 9:16 editing,
thumbnail generation, metadata creation, and Google Drive backup pipeline.

Used inside the Kaggle GPU script-kernel AND directly importable for unit tests.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import textwrap
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageDraw, ImageFont

HOOK_KEYWORDS = {
    "secret", "mistake", "galti", "truth", "sach", "hack", "trick", "free", "viral",
    "stop", "ruko", "never", "kabhi", "best", "top", "money", "paisa", "earning",
    "income", "ai", "future", "tip", "warning", "shocking", "amazing", "why", "kyu",
    "kaise", "how", "rupees", "lakh", "crore", "profit", "loss", "simple", "easy",
    "fast", "step", "reason", "biggest", "sabse", "bada", "real", "fact", "listen",
}


@dataclass
class TranscriptSegment:
    start: float
    end: float
    text: str


@dataclass
class CandidateClip:
    start_sec: float
    end_sec: float
    text: str
    segments: list[TranscriptSegment] = field(default_factory=list)
    viral_score: int = 50
    score_reason: str = ""
    title: str = ""
    description: str = ""
    hashtags: list[str] = field(default_factory=list)
    pinned_comment: str = ""
    hook_text: str = ""
    content_hash: str = ""


def compute_clip_hash(source_hash: str, start_sec: float, end_sec: float, bucket_sec: int = 5) -> str:
    s_b = int(round(start_sec / bucket_sec)) * bucket_sec
    e_b = int(round(end_sec / bucket_sec)) * bucket_sec
    return hashlib.sha256(f"{source_hash}:{s_b}:{e_b}".encode("utf-8")).hexdigest()


def build_candidate_windows(
    segments: list[TranscriptSegment],
    min_sec: float = 25.0,
    max_sec: float = 55.0,
    max_candidates: int = 8,
) -> list[CandidateClip]:
    """Group transcript segments into non-overlapping Shorts-length candidate windows."""
    if not segments:
        return []
    candidates: list[CandidateClip] = []
    i = 0
    n = len(segments)
    while i < n:
        win_segs: list[TranscriptSegment] = []
        start = segments[i].start
        j = i
        while j < n:
            seg = segments[j]
            dur = seg.end - start
            if dur > max_sec and win_segs:
                break
            win_segs.append(seg)
            j += 1
            if dur >= min_sec:
                # Prefer stopping at sentence punctuation when available
                if seg.text.strip().endswith((".", "!", "?", "।")) or dur >= max_sec * 0.85:
                    break
        if win_segs:
            end = win_segs[-1].end
            dur = end - start
            if dur >= max(8.0, min_sec * 0.5):
                text = " ".join(s.text.strip() for s in win_segs if s.text.strip())
                candidates.append(
                    CandidateClip(start_sec=round(start, 2), end_sec=round(end, 2), text=text, segments=win_segs)
                )
        i = max(i + 1, j)
        if len(candidates) >= max_candidates * 2:
            break
    return candidates


def score_candidate_local(cand: CandidateClip) -> tuple[int, str]:
    """Deterministic local heuristic scorer used when no AI API key is connected."""
    text = cand.text or ""
    words = re.findall(r"[\w']+", text.lower())
    dur = max(1.0, cand.end_sec - cand.start_sec)
    wpm = (len(words) / dur) * 60.0

    score = 45
    reasons: list[str] = []

    kw_hits = sorted({w for w in words if w in HOOK_KEYWORDS})
    if kw_hits:
        bonus = min(28, len(kw_hits) * 7)
        score += bonus
        reasons.append(f"Hook keywords: {', '.join(kw_hits[:4])}")

    if "?" in text or "!" in text:
        score += 10
        reasons.append("Strong question/excitement tone")

    if re.search(r"\b\d+\b", text):
        score += 7
        reasons.append("Specific number/listicle appeal")

    # Ideal energetic speaking pace for Shorts: 110–190 wpm
    if 110 <= wpm <= 195:
        score += 10
        reasons.append("Good Shorts pacing")
    elif wpm < 70:
        score -= 8

    # First 5 seconds hook check
    first_words = set(words[:12])
    if first_words & HOOK_KEYWORDS:
        score += 8
        reasons.append("Fast opening hook")

    final = max(10, min(98, int(score)))
    return final, (" • ".join(reasons) if reasons else "Balanced speech pacing and length.")


def generate_metadata_local(cand: CandidateClip, language: str = "hinglish", source_title: str = "") -> dict[str, Any]:
    """Smart local metadata generator (no API key needed)."""
    raw = re.sub(r"\s+", " ", (cand.text or source_title or "Viral Short")).strip()
    snippet = " ".join(raw.split()[:9]).rstrip(".,!?")
    if len(snippet) < 10 and source_title:
        snippet = source_title[:50].strip()

    hook_words = raw.upper().split()[:4]
    hook = " ".join(hook_words).strip(".,!?")[:30] or "DEKHO YE TRICK!"

    if language == "hindi":
        title = f"{snippet} | ज़रूर देखें! #shorts"[:95]
        desc = f"{raw[:220]}...\n\nAise hi useful Shorts ke liye channel ko subscribe karein!"
        pinned = "आपको यह टिप कैसी लगी? कमेंट में बताएं!"
        tags = ["#shorts", "#hindi", "#india", "#viral", "#tips"]
    elif language == "english":
        title = f"{snippet} | Watch Till The End! #shorts"[:95]
        desc = f"{raw[:220]}...\n\nSubscribe for daily high-value Shorts!"
        pinned = "What did you think about this? Drop a comment below!"
        tags = ["#shorts", "#viral", "#trending", "#tips", "#learn"]
    else:
        # Hinglish default
        title = f"{snippet} — Ye Zaroor Dekho! #shorts"[:95]
        desc = f"{raw[:220]}...\n\nRoz naye Hinglish Shorts ke liye Subscribe karein!"
        pinned = "Aapko ye point kaisa laga? Comment me zaroor batayein!"
        tags = ["#shorts", "#hinglish", "#india", "#viral", "#trending"]

    return {
        "title": title,
        "description": desc,
        "hashtags": tags,
        "pinned_comment": pinned,
        "hook_text": hook,
    }


def _extract_json_block(text: str) -> dict[str, Any] | list[Any] | None:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except Exception:
        m = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", cleaned)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:
                return None
    return None


def score_and_generate_metadata(
    candidates: list[CandidateClip],
    *,
    source_title: str = "",
    language: str = "hinglish",
    groq_api_key: str = "",
    groq_model: str = "openai/gpt-oss-120b",
    gemini_api_key: str = "",
    gemini_model: str = "gemini-3.5-flash-lite",
    provider_order: str = "groq,gemini,local",
) -> list[CandidateClip]:
    """Score viral moments and create metadata using Groq -> Gemini -> local fallback."""
    if not candidates:
        return []

    order = [p.strip().lower() for p in provider_order.split(",") if p.strip()]
    if "local" not in order:
        order.append("local")

    compact = [
        {"idx": i, "start": c.start_sec, "end": c.end_sec, "text": c.text[:600]}
        for i, c in enumerate(candidates)
    ]
    lang_label = {"hinglish": "Hinglish (Hindi in Roman script)", "hindi": "Hindi", "english": "English"}.get(
        language, "Hinglish"
    )
    prompt = (
        f"You are a viral YouTube Shorts editor for an Indian audience.\n"
        f"Source video title: {source_title or 'Video'}\n"
        f"Output language: {lang_label}\n"
        f"Score each clip 0-100 for Shorts virality and write catchy metadata.\n"
        f"Return STRICT JSON array where each item has keys:\n"
        f"idx (int), viral_score (int), score_reason (str), title (str <=90 chars with #shorts), "
        f"description (str), hashtags (array of 5 tags starting with #), pinned_comment (str), "
        f"hook_text (3-5 UPPERCASE words for overlay).\n"
        f"Clips:\n{json.dumps(compact, ensure_ascii=False)}"
    )

    ai_items: list[dict[str, Any]] | None = None
    for provider in order:
        if provider == "groq" and groq_api_key:
            try:
                resp = httpx.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_api_key}"},
                    json={
                        "model": groq_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.4,
                        "max_tokens": 2000,
                    },
                    timeout=45.0,
                )
                if resp.status_code == 200:
                    content = resp.json()["choices"][0]["message"]["content"]
                    parsed = _extract_json_block(content)
                    if isinstance(parsed, list):
                        ai_items = parsed
                        break
                    if isinstance(parsed, dict) and isinstance(parsed.get("clips"), list):
                        ai_items = parsed["clips"]
                        break
            except Exception:
                continue
        elif provider == "gemini" and gemini_api_key:
            try:
                resp = httpx.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent",
                    params={"key": gemini_api_key},
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=45.0,
                )
                if resp.status_code == 200:
                    parts = resp.json()["candidates"][0]["content"]["parts"]
                    text = "".join(p.get("text", "") for p in parts)
                    parsed = _extract_json_block(text)
                    if isinstance(parsed, list):
                        ai_items = parsed
                        break
                    if isinstance(parsed, dict) and isinstance(parsed.get("clips"), list):
                        ai_items = parsed["clips"]
                        break
            except Exception:
                continue
        elif provider == "local":
            break

    ai_by_idx = {int(item["idx"]): item for item in (ai_items or []) if isinstance(item, dict) and "idx" in item}

    for i, cand in enumerate(candidates):
        ai = ai_by_idx.get(i)
        if ai:
            cand.viral_score = max(0, min(100, int(ai.get("viral_score", 70))))
            cand.score_reason = str(ai.get("score_reason", "AI viral score"))
            cand.title = str(ai.get("title", ""))[:98]
            cand.description = str(ai.get("description", ""))
            tags = ai.get("hashtags") or []
            cand.hashtags = [t if str(t).startswith("#") else f"#{t}" for t in tags][:8]
            cand.pinned_comment = str(ai.get("pinned_comment", ""))
            cand.hook_text = str(ai.get("hook_text", ""))[:36].upper()
        else:
            sc, reason = score_candidate_local(cand)
            meta = generate_metadata_local(cand, language=language, source_title=source_title)
            cand.viral_score = sc
            cand.score_reason = f"[Local Scoring] {reason}"
            cand.title = meta["title"]
            cand.description = meta["description"]
            cand.hashtags = meta["hashtags"]
            cand.pinned_comment = meta["pinned_comment"]
            cand.hook_text = meta["hook_text"]

    return sorted(candidates, key=lambda c: c.viral_score, reverse=True)


# ---------------------------------------------------------------------------
# ASS CAPTIONS (Animated-style Shorts captions + hook banner)
# ---------------------------------------------------------------------------
def _fmt_ass_time(seconds: float) -> str:
    s = max(0.0, seconds)
    hh = int(s // 3600)
    mm = int((s % 3600) // 60)
    ss = s % 60
    return f"{hh}:{mm:02d}:{ss:05.2f}"


def generate_ass_subtitles(
    segments: list[TranscriptSegment],
    clip_start: float,
    hook_text: str,
    out_path: Path,
    style: str = "bold_yellow",
) -> Path:
    """Write a 1080x1920 ASS subtitle file with hook overlay (first 3s) and chunked pop captions."""
    palette = {
        "bold_yellow": ("&H0015CCFA", "&H00FFFFFF", "&H00000000"),
        "clean_white": ("&H00FFFFFF", "&H00E2E8F0", "&H00111111"),
        "neon_pop": ("&H0099D334", "&H00FFFFFF", "&H00000000"),
    }
    primary, secondary, outline = palette.get(style, palette["bold_yellow"])

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,64,{primary},{secondary},{outline},&H99000000,-1,0,0,0,100,100,0,0,1,6,3,2,70,70,320,1
Style: Hook,DejaVu Sans,74,&H0000FFFF,&H00FFFFFF,&H00000000,&HCC000000,-1,0,0,0,100,100,1,0,3,8,0,8,60,60,210,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    clean_hook = re.sub(r"[{}\\\r\n]", " ", hook_text or "").strip().upper()
    if clean_hook:
        lines.append(
            f"Dialogue: 2,0:00:00.00,0:00:03.20,Hook,,0,0,0,,{{\\fad(120,250)\\fscx108\\fscy108}}{clean_hook}\n"
        )

    for seg in segments:
        rel_start = max(0.0, seg.start - clip_start)
        rel_end = max(rel_start + 0.4, seg.end - clip_start)
        words = seg.text.strip().split()
        if not words:
            continue
        # Chunk into 4-word Shorts phrases
        chunk_size = 4
        chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
        chunk_dur = (rel_end - rel_start) / len(chunks)
        for ci, chunk in enumerate(chunks):
            cs = rel_start + ci * chunk_dur
            ce = cs + chunk_dur
            safe_txt = re.sub(r"[{}\\\r\n]", " ", chunk).upper()
            lines.append(
                f"Dialogue: 1,{_fmt_ass_time(cs)},{_fmt_ass_time(ce)},Caption,,0,0,0,,{{\\fscx95\\fscy95\\t(0,80,\\fscx104\\fscy104)}}{safe_txt}\n"
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(lines), encoding="utf-8")
    return out_path


def render_vertical_short(
    input_video: Path,
    out_video: Path,
    start_sec: float,
    end_sec: float,
    ass_path: Path | None = None,
) -> bool:
    """Cut clip and render 1080x1920 vertical Short with blur-fill, burned captions, and loudnorm."""
    if not shutil.which("ffmpeg"):
        return False
    dur = max(1.0, end_sec - start_sec)
    out_video.parent.mkdir(parents=True, exist_ok=True)

    # Smart 9:16 blur-fill keeps horizontal speakers fully visible without awkward face cuts
    vf_base = (
        "[0:v]split=2[bg][fg];"
        "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:5[bgb];"
        "[fg]scale=1080:-2:force_original_aspect_ratio=decrease[fgs];"
        "[bgb][fgs]overlay=(W-w)/2:(H-h)/2[v0]"
    )
    if ass_path and ass_path.exists():
        escaped_ass = str(ass_path).replace("\\", "/").replace(":", "\\:")
        filter_complex = f"{vf_base};[v0]ass='{escaped_ass}'[vout]"
    else:
        filter_complex = f"{vf_base};[v0]copy[vout]"

    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{start_sec:.2f}",
        "-t",
        f"{dur:.2f}",
        "-i",
        str(input_video),
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
        "-map",
        "0:a?",
        "-af",
        "loudnorm=I=-14:TP=-1.5:LRA=11",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-ar",
        "44100",
        "-movflags",
        "+faststart",
        str(out_video),
    ]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=300)
    return res.returncode == 0 and out_video.exists()


def generate_short_thumbnail(video_path: Path, out_thumb: Path, hook_text: str, title: str) -> Path:
    """Extract frame at 1.2s and overlay high-contrast bold Hinglish hook/title text (9:16)."""
    raw_frame = out_thumb.with_suffix(".frame.jpg")
    extracted = False
    if shutil.which("ffmpeg") and video_path.exists():
        res = subprocess.run(
            ["ffmpeg", "-y", "-ss", "1.2", "-i", str(video_path), "-frames:v", "1", "-q:v", "2", str(raw_frame)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        extracted = res.returncode == 0 and raw_frame.exists()

    if extracted:
        img = Image.open(raw_frame).convert("RGB").resize((1080, 1920))
        try:
            raw_frame.unlink()
        except OSError:
            pass
    else:
        img = Image.new("RGB", (1080, 1920), (15, 23, 42))

    overlay = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    # Dark gradient band for crisp text legibility
    od.rectangle((0, 0, 1080, 540), fill=(0, 0, 0, 110))
    od.rectangle((0, 1250, 1080, 1920), fill=(0, 0, 0, 155))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(img)

    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    hook_font = ImageFont.truetype(font_path, 96) if Path(font_path).exists() else ImageFont.load_default()
    sub_font = ImageFont.truetype(font_path, 52) if Path(font_path).exists() else ImageFont.load_default()

    hook_lines = textwrap.wrap((hook_text or "WATCH NOW").upper(), width=12)[:3]
    hy = 170
    for line in hook_lines:
        bb = draw.textbbox((0, 0), line, font=hook_font)
        tw = bb[2] - bb[0]
        draw.text(((1080 - tw) / 2 + 5, hy + 5), line, fill=(0, 0, 0), font=hook_font)
        draw.text(((1080 - tw) / 2, hy), line, fill=(250, 204, 21), font=hook_font)
        hy += 110

    title_lines = textwrap.wrap(title.replace("#shorts", "").strip(), width=24)[:3]
    ty = 1360
    for line in title_lines:
        bb = draw.textbbox((0, 0), line, font=sub_font)
        tw = bb[2] - bb[0]
        draw.text(((1080 - tw) / 2 + 3, ty + 3), line, fill=(0, 0, 0), font=sub_font)
        draw.text(((1080 - tw) / 2, ty), line, fill=(255, 255, 255), font=sub_font)
        ty += 68

    out_thumb.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_thumb, format="JPEG", quality=90)
    return out_thumb


def upload_file_to_drive(
    access_token: str,
    file_path: Path,
    folder_id: str,
    mime_type: str,
    remote_name: str | None = None,
) -> str:
    """Upload a completed MP4/thumbnail/JSON file straight to Google Drive Output folder."""
    if not access_token or not folder_id or not file_path.exists():
        return ""
    meta = {"name": remote_name or file_path.name, "parents": [folder_id]}
    with open(file_path, "rb") as f:
        resp = httpx.post(
            "https://www.googleapis.com/upload/drive/v3/files",
            params={"uploadType": "multipart", "fields": "id"},
            headers={"Authorization": f"Bearer {access_token}"},
            files={
                "metadata": ("metadata.json", json.dumps(meta), "application/json"),
                "file": (file_path.name, f, mime_type),
            },
            timeout=180.0,
        )
    if resp.status_code in (200, 201):
        return resp.json().get("id", "")
    return ""


def check_deadline(start_monotonic: float, duration_limit_min: int, safety_buffer_min: int = 5) -> bool:
    """Return True while there is still safe processing time left before hard timeout."""
    max_sec = max(60, (duration_limit_min - safety_buffer_min) * 60)
    return (time.monotonic() - start_monotonic) < max_sec


def should_skip_completed(content_hash: str, completed_hashes: set[str]) -> bool:
    """Resume helper: never re-render or re-upload an already completed clip."""
    return content_hash in completed_hashes
