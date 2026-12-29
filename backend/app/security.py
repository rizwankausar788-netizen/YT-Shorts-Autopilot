"""Security primitives: Fernet secret encryption, masking, log redaction,
PBKDF2 password hashing, and HMAC-signed session tokens.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings

_PBKDF2_ITERATIONS = 310_000

# Patterns scrubbed from logs & technical error details
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"gsk_[A-Za-z0-9_\-]{12,}"), "gsk_••••REDACTED"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "AIza••••REDACTED"),
    (re.compile(r"ya29\.[0-9A-Za-z_\-\.]+"), "ya29.••••REDACTED"),
    (re.compile(r"1//[0-9A-Za-z_\-\.]{20,}"), "1//••••REDACTED"),
    (re.compile(r"GOCSPX-[0-9A-Za-z_\-]{12,}"), "GOCSPX-••••REDACTED"),
    (re.compile(r"KGAT_[0-9A-Za-z_\-]{10,}"), "KGAT_••••REDACTED"),
    (re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.=]+", re.IGNORECASE), r"\1••••REDACTED"),
    (
        re.compile(
            r'("(?:api_key|apiKey|client_secret|refresh_token|access_token|token|key|password)"\s*:\s*")([^"]+)(")',
            re.IGNORECASE,
        ),
        r"\1••••REDACTED\3",
    ),
]


def redact_secrets(text: str | None) -> str:
    """Scrub known token and key formats from any string before logging or displaying."""
    if not text:
        return ""
    cleaned = str(text)
    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


class SecretRedactingFilter(logging.Filter):
    """Logging filter that redacts secrets from every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            redacted = redact_secrets(msg)
            if redacted != msg:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True


def _write_key_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _load_or_create_fernet_key() -> bytes:
    settings = get_settings()
    if settings.master_encryption_key:
        raw = settings.master_encryption_key.strip().encode("utf-8")
        # Validate it is a valid Fernet key; if user pasted an arbitrary passphrase, derive one deterministically
        try:
            Fernet(raw)
            return raw
        except Exception:
            digest = hashlib.sha256(raw).digest()
            return base64.urlsafe_b64encode(digest)

    key_file = settings.master_key_file
    if key_file.exists():
        raw = key_file.read_bytes().strip()
        Fernet(raw)  # sanity check
        return raw

    generated = Fernet.generate_key()
    _write_key_file(key_file, generated)
    return generated


def get_fernet() -> Fernet:
    return Fernet(_load_or_create_fernet_key())


def encrypt_json(payload: dict[str, Any]) -> str:
    """Encrypt a dictionary as a Fernet token string for DB storage."""
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return get_fernet().encrypt(raw).decode("utf-8")


def decrypt_json(token: str | None) -> dict[str, Any]:
    """Decrypt a Fernet token back into a dictionary."""
    if not token:
        return {}
    try:
        decrypted = get_fernet().decrypt(token.encode("utf-8"))
        return json.loads(decrypted.decode("utf-8"))
    except (InvalidToken, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("Saved secret decrypt nahi ho saka — MASTER_ENCRYPTION_KEY check karein.") from exc


def mask_secret(value: str | None, keep_prefix: int = 4, keep_suffix: int = 4) -> str:
    """Return a masked display string without exposing the full secret."""
    if not value:
        return ""
    s = str(value).strip()
    if len(s) <= keep_suffix + 2:
        return "••••"
    if len(s) <= keep_prefix + keep_suffix + 2:
        return "••••" + s[-min(keep_suffix, 3):]
    prefix = s[:keep_prefix]
    suffix = s[-keep_suffix:]
    return f"{prefix}••••{suffix}"


def hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    """Hash password with PBKDF2-HMAC-SHA256 and a random per-user salt."""
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return digest.hex(), salt.hex()


def verify_password(password: str, expected_hash_hex: str, salt_hex: str) -> bool:
    computed, _ = hash_password(password, salt_hex=salt_hex)
    return hmac.compare_digest(computed, expected_hash_hex)


def _get_session_secret() -> bytes:
    settings = get_settings()
    if settings.session_secret_env:
        return settings.session_secret_env.encode("utf-8")
    key_file = settings.session_secret_file
    if key_file.exists():
        return key_file.read_bytes().strip()
    generated = secrets.token_urlsafe(48).encode("utf-8")
    _write_key_file(key_file, generated)
    return generated


def create_session_token(user_id: int, username: str) -> str:
    """Create a compact HMAC-SHA256 signed session token."""
    settings = get_settings()
    now = int(time.time())
    payload = {
        "uid": user_id,
        "usr": username,
        "iat": now,
        "exp": now + settings.session_ttl_seconds,
        "nonce": secrets.token_hex(8),
    }
    encoded = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("utf-8").rstrip("=")
    sig = hmac.new(_get_session_secret(), encoded.encode("utf-8"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("utf-8").rstrip("=")
    return f"{encoded}.{sig_b64}"


def verify_session_token(token: str | None) -> dict[str, Any] | None:
    """Verify signature and expiration; return payload dict or None."""
    if not token or "." not in token:
        return None
    try:
        encoded, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(_get_session_secret(), encoded.encode("utf-8"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("utf-8").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return None
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None
