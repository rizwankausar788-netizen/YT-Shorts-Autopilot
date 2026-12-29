"""Duplicate detection helpers for source videos and rendered clips."""
from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qs, urlparse


_YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def extract_youtube_video_id(url: str) -> str | None:
    """Extract canonical 11-char YouTube video ID from common URL formats."""
    raw = (url or "").strip()
    if _YT_ID_RE.match(raw):
        return raw
    try:
        parsed = urlparse(raw)
    except Exception:
        return None
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host in ("youtu.be",):
        vid = parsed.path.lstrip("/").split("/")[0]
        return vid if _YT_ID_RE.match(vid) else None
    if host in ("youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com"):
        if parsed.path == "/watch":
            vid = parse_qs(parsed.query).get("v", [""])[0]
            return vid if _YT_ID_RE.match(vid) else None
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            return parts[1] if _YT_ID_RE.match(parts[1]) else None
    return None


def compute_source_hash(source_type: str, source_ref: str) -> str:
    """Deterministic SHA-256 hash so identical sources are never queued twice."""
    st = source_type.strip().lower()
    ref = source_ref.strip()
    if st == "url":
        yt_id = extract_youtube_video_id(ref)
        canonical = f"yt:{yt_id}" if yt_id else f"url:{ref.lower().rstrip('/')}"
    elif st == "drive":
        canonical = f"drive:{ref}"
    elif st == "upload":
        canonical = f"upload:{ref}"
    else:
        canonical = f"{st}:{ref}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_file_sha256(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_clip_hash(source_hash: str, start_sec: float, end_sec: float, bucket_sec: int = 5) -> str:
    """Hash source + rounded start/end window so minor timing jitter doesn't re-upload duplicates."""
    s_bucket = int(round(start_sec / bucket_sec)) * bucket_sec
    e_bucket = int(round(end_sec / bucket_sec)) * bucket_sec
    raw = f"{source_hash}:{s_bucket}:{e_bucket}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
