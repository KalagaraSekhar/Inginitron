import hashlib
import secrets
from datetime import datetime, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from app.auth.config import get_jwt_secret, access_lifetime, refresh_lifetime, ACCESS_TOKEN_MINUTES

_hasher = PasswordHasher()

def hash_password(password: str) -> str:
    return _hasher.hash(password)

def verify_password(password: str, encoded: str) -> bool:
    try:
        return _hasher.verify(encoded, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False

def create_access_token(user_id: str, family_id: str) -> str:
    now = datetime.now(timezone.utc)

    return jwt.encode(
        {
            "sub": user_id,
            "type": "access",
            "sid": family_id,
            "jti": secrets.token_urlsafe(16),
            "iat": now,
            "exp": now + access_lifetime(),
        },
        get_jwt_secret(),
        algorithm="HS256",
    )

def decode_access_token(token: str) -> dict:
    data = jwt.decode(token, get_jwt_secret(), algorithms=["HS256"],
                      options={"require": ["sub", "type", "iat", "exp"]})
    if data.get("type") != "access":
        raise jwt.InvalidTokenError("Wrong token type")
    return data

def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)

def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def refresh_expiry():
    return datetime.now(timezone.utc) + refresh_lifetime()

def access_expires_in():
    return ACCESS_TOKEN_MINUTES * 60
