import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv(override=False)

ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "15"))
REFRESH_TOKEN_DAYS = int(os.getenv("REFRESH_TOKEN_DAYS", "30"))
SESSION_INACTIVITY_DAYS = int(os.getenv("SESSION_INACTIVITY_DAYS", "7"))
COOKIE_NAME = os.getenv("AUTH_COOKIE_NAME", "devpilot_refresh")
COOKIE_SECURE = os.getenv("AUTH_COOKIE_SECURE", "false").lower() == "true"
COOKIE_SAMESITE = os.getenv("AUTH_COOKIE_SAMESITE", "strict").lower()

def get_database_url():
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is required.")
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url

def get_jwt_secret():
    secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if len(secret) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters.")
    return secret

def cookie_options():
    if COOKIE_SAMESITE not in {"strict", "lax", "none"}:
        raise RuntimeError("AUTH_COOKIE_SAMESITE must be strict, lax, or none.")
    if COOKIE_SAMESITE == "none" and not COOKIE_SECURE:
        raise RuntimeError("SameSite=None requires AUTH_COOKIE_SECURE=true.")
    return dict(httponly=True, secure=COOKIE_SECURE, samesite=COOKIE_SAMESITE, path="/api/auth")

def access_lifetime():
    return timedelta(minutes=ACCESS_TOKEN_MINUTES)

def refresh_lifetime():
    return timedelta(days=REFRESH_TOKEN_DAYS)
