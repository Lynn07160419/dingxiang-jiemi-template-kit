from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import time
import unicodedata
from typing import Any

from .config import Settings


# Generic names keep this template independent from either source event.
COOKIE_NAME = "orienteering_session"
SESSION_COOKIE_NAMES = {
    "team": "orienteering_team_session",
    "staff": "orienteering_staff_session",
    "admin": "orienteering_admin_session",
    "tester": "orienteering_tester_session",
}


def token_hash(settings: Settings, token: str) -> str:
    return hmac.new(settings.session_secret.encode(), token.encode(), hashlib.sha256).hexdigest()


def create_session(
    con: sqlite3.Connection,
    settings: Settings,
    actor_type: str,
    actor_id: str,
    actor_label: str,
) -> tuple[str, str, float]:
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    now = time.time()
    expires_at = now + float(settings.data["security"].get("session_ttl_hours", 12)) * 3600
    con.execute(
        """
        INSERT INTO sessions(token_hash, actor_type, actor_id, actor_label, csrf_token, expires_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (token_hash(settings, token), actor_type, str(actor_id), actor_label, csrf, expires_at, now),
    )
    return token, csrf, expires_at


def get_session(con: sqlite3.Connection, settings: Settings, token: str | None) -> sqlite3.Row | None:
    if not token:
        return None
    hashed = token_hash(settings, token)
    row = con.execute("SELECT * FROM sessions WHERE token_hash = ?", (hashed,)).fetchone()
    if not row:
        return None
    if row["expires_at"] <= time.time():
        return None
    return row


def delete_session(con: sqlite3.Connection, settings: Settings, token: str | None) -> None:
    if token:
        con.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(settings, token),))


def sign_value(settings: Settings, purpose: str, value: str) -> str:
    message = f"{purpose}:{value}".encode()
    digest = hmac.new(settings.data["security"]["qr_secret"].encode(), message, hashlib.sha256).hexdigest()
    return digest[:24]


def verify_signed_value(settings: Settings, purpose: str, value: str, signature: str) -> bool:
    expected = sign_value(settings, purpose, value)
    return hmac.compare_digest(expected, signature or "")


def normalize_digits(value: Any) -> str:
    normalized = unicodedata.normalize("NFKC", str(value or ""))
    return "".join(char for char in normalized if char.isdigit())


PERSON_NAME_SEPARATORS = frozenset("·•‧∙⋅・･")


def normalize_person_name(value: Any) -> str:
    """Normalize harmless typing differences in a captain name.

    The student ID remains the unique login key. This comparison only makes the
    secondary name check tolerant of full-width forms, whitespace and common
    variants of the middle dot used in transliterated names.
    """
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return "".join(
        char
        for char in normalized
        if not char.isspace() and char not in PERSON_NAME_SEPARATORS
    )


def login_rate_limited(con: sqlite3.Connection, attempt_key: str, limit: int, window: int = 900) -> bool:
    cutoff = time.time() - window
    con.execute("DELETE FROM login_attempts WHERE attempted_at < ?", (cutoff - 3600,))
    row = con.execute(
        "SELECT COUNT(*) AS count FROM login_attempts WHERE attempt_key = ? AND succeeded = 0 AND attempted_at >= ?",
        (attempt_key, cutoff),
    ).fetchone()
    return bool(row and row["count"] >= limit)


def record_login_attempt(con: sqlite3.Connection, attempt_key: str, succeeded: bool) -> None:
    con.execute(
        "INSERT INTO login_attempts(attempt_key, succeeded, attempted_at) VALUES (?, ?, ?)",
        (attempt_key, int(succeeded), time.time()),
    )
