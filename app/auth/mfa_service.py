"""MFA primitives for INGINITRON."""
import hashlib
import os
import secrets
from datetime import datetime, timezone

import pyotp
from cryptography.fernet import Fernet, InvalidToken


def _fernet() -> Fernet:
    key = os.getenv("MFA_ENCRYPTION_KEY", "").strip()
    if not key:
        raise RuntimeError("MFA_ENCRYPTION_KEY is not configured.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("MFA_ENCRYPTION_KEY is invalid.") from exc


def encrypt_totp_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode("utf-8")).decode("ascii")


def decrypt_totp_secret(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("Stored MFA secret cannot be decrypted; verify MFA_ENCRYPTION_KEY.") from exc


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, account_name: str, issuer: str = "INGINITRON") -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=account_name, issuer_name=issuer)


def matching_totp_counter(secret: str, code: str, now: datetime | None = None) -> int | None:
    """Accept current or previous 30-second counter; reject future codes."""
    if not isinstance(code, str) or not code.isdigit() or len(code) != 6:
        return None
    now = now or datetime.now(timezone.utc)
    totp = pyotp.TOTP(secret)
    current = totp.timecode(now)
    for counter in (current - 1, current):
        if counter >= 0 and secrets.compare_digest(totp.generate_otp(counter), code):
            return counter
    return None


def new_recovery_codes(count: int = 10) -> list[str]:
    return [secrets.token_urlsafe(12) for _ in range(count)]


def hash_recovery_code(code: str) -> str:
    normalized = "".join(code.split()).lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
