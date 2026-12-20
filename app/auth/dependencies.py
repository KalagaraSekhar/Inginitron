
import jwt

from datetime import timedelta
from app.auth.config import SESSION_INACTIVITY_DAYS
from fastapi import Depends, HTTPException
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy.orm import Session
from collections.abc import Generator
from app.auth.database import get_db,session_factory
from app.auth.models import RefreshSession, User, utc_now
from app.auth.security import decode_access_token


_bearer = HTTPBearer(auto_error=False)

INACTIVITY_LIMIT = timedelta(days=SESSION_INACTIVITY_DAYS)
ACTIVITY_UPDATE_INTERVAL = timedelta(minutes=5)


def unauthorized():
    return HTTPException(
        status_code=401,
        detail="Invalid or expired authentication session.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_authenticated_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized()

    try:
        payload = decode_access_token(credentials.credentials)

        if not payload.get("sid"):
            raise unauthorized()

        return payload

    except (jwt.InvalidTokenError, RuntimeError):
        raise unauthorized()


def get_current_user(
    payload: dict = Depends(get_authenticated_token),
    db: Session = Depends(get_db),
) -> User:

    now = utc_now()
    family_id = payload.get("sid")
    user_id = payload.get("sub")

    # Find the currently active refresh session in this family.
    session = (
        db.query(RefreshSession)
        .filter(
            RefreshSession.family_id == family_id,
            RefreshSession.user_id == user_id,
            RefreshSession.revoked_at.is_(None),
        )
        .order_by(RefreshSession.created_at.desc())
        .first()
    )

    if session is None:
        raise unauthorized()

    absolute_expiry = session.absolute_expires_at
    last_seen = session.last_seen_at

    if absolute_expiry.tzinfo is None:
        absolute_expiry = absolute_expiry.replace(tzinfo=now.tzinfo)

    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=now.tzinfo)

    if now >= absolute_expiry:
        raise unauthorized()

    if now - last_seen > INACTIVITY_LIMIT:
        raise unauthorized()

    user = (
        db.query(User)
        .filter(
            User.id == user_id,
            User.is_active.is_(True),
        )
        .one_or_none()
    )

    if user is None:
        raise unauthorized()

    # Throttle writes: update activity at most once every five minutes.
    if now - last_seen >= ACTIVITY_UPDATE_INTERVAL:
        session.last_seen_at = now
        db.commit()

    return user


def get_patch_auth_context(
    payload: dict = Depends(get_authenticated_token),
) -> Generator[tuple[Session, User], None, None]:
    # Do not create a database session until the bearer token is valid.
    db = session_factory()()

    try:
        user = get_current_user(payload=payload, db=db)
        yield db, user
    finally:
        db.close()