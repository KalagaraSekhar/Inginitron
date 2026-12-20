"""HMAC request authentication with persistent nonce replay protection."""
from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
import time
from pathlib import Path


ENDPOINT_PATH = "/v1/runs"
MAX_CLOCK_SKEW_SECONDS = 60


def canonical_request(timestamp: str, nonce: str, body_sha256: str, config_header: str) -> bytes:
    return "\n".join((
        "POST",
        ENDPOINT_PATH,
        timestamp,
        nonce,
        body_sha256,
        config_header,
    )).encode("utf-8")


def _consume_nonce(nonce: str, now: int, db_path: str) -> bool:
    path = Path(db_path)
    if db_path != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=5)
    try:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS used_nonces "
            "(nonce TEXT PRIMARY KEY, created_at INTEGER NOT NULL)"
        )
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "DELETE FROM used_nonces WHERE created_at < ?",
            (now - 2 * MAX_CLOCK_SKEW_SECONDS,),
        )
        try:
            connection.execute(
                "INSERT INTO used_nonces(nonce, created_at) VALUES (?, ?)",
                (nonce, now),
            )
        except sqlite3.IntegrityError:
            connection.rollback()
            return False
        connection.commit()
        return True
    finally:
        connection.close()


def verify_signed_request(
    *,
    timestamp: str,
    nonce: str,
    body_sha256: str,
    config_header: str,
    signature: str,
    body: bytes,
    secret: str,
    nonce_db: str,
    now: int | None = None,
) -> bool:
    current = int(time.time()) if now is None else int(now)
    if len(secret.encode("utf-8")) < 32:
        return False
    if not timestamp.isdigit() or abs(current - int(timestamp)) > MAX_CLOCK_SKEW_SECONDS:
        return False
    if not nonce or len(nonce) > 128 or len(signature) != 64:
        return False
    actual_hash = hashlib.sha256(body).hexdigest()
    if not hmac.compare_digest(actual_hash, body_sha256):
        return False
    expected = hmac.new(
        secret.encode("utf-8"),
        canonical_request(timestamp, nonce, body_sha256, config_header),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature.lower()):
        return False
    return _consume_nonce(nonce, current, nonce_db)
