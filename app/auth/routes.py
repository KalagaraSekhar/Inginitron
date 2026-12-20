from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from datetime import timezone
from uuid import uuid4
from app.auth.config import SESSION_INACTIVITY_DAYS, REFRESH_TOKEN_DAYS
from app.auth.config import COOKIE_NAME, COOKIE_SECURE, COOKIE_SAMESITE, cookie_options
from app.auth.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import RefreshSession, User, utc_now
from app.auth.schemas import LoginRequest, ProfileUpdate, RegisterRequest, TokenResponse, UserResponse
from app.auth.mfa_schemas import MfaChallengeResponse
from app.auth.mfa_routes import create_login_challenge
from app.auth.security import (access_expires_in, create_access_token, hash_password,
    hash_refresh_token, new_refresh_token, refresh_expiry, verify_password)

router = APIRouter(prefix="/api/auth", tags=["authentication"])

def _set_cookie(response: Response, token: str, expires_at=None):
    remaining = (
        max(0, int((expires_at - utc_now()).total_seconds()))
        if expires_at else REFRESH_TOKEN_DAYS * 86400
    )
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=remaining,
        **cookie_options(),
    )


def _issue(db: Session, user: User, commit: bool = True):
    now = utc_now()
    raw = new_refresh_token()
    absolute_expiry = refresh_expiry()
    family_id = str(uuid4())

    db.add(
        RefreshSession(
            user_id=user.id,
            token_hash=hash_refresh_token(raw),
            expires_at=absolute_expiry,
            absolute_expires_at=absolute_expiry,
            last_seen_at=now,
            family_id=family_id,
        )
    )

    if commit:
        db.commit()

    return raw, create_access_token(user.id, family_id), absolute_expiry

def _clear_cookie(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/api/auth", httponly=True,
                           secure=COOKIE_SECURE, samesite=COOKIE_SAMESITE)


def _conflict(db: Session, user_id: str | None, email: str | None, username: str | None):
    """Name the field that is already in use, ignoring the caller's own account."""
    def taken(column, value):
        match = db.query(User.id).filter(column == value).first() if value else None
        return match is not None and match[0] != user_id
    if taken(User.email, email):
        return HTTPException(409, "An account with this email already exists.")
    if taken(User.username, username):
        return HTTPException(409, "That username is already taken.")
    return None

@router.post("/register", response_model=UserResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if conflict := _conflict(db, None, payload.email, payload.username):
        raise conflict
    user = User(email=payload.email, password_hash=hash_password(payload.password), role="user", is_active=True,
                full_name=payload.full_name)
    if payload.username:
        user.username = payload.username
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        # Another request claimed the email or username after the check above.
        db.rollback()
        raise (_conflict(db, None, payload.email, payload.username)
               or HTTPException(409, "An account with these details already exists."))
    return user

@router.post("/login", response_model=TokenResponse | MfaChallengeResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = (
    db.query(User)
    .filter(User.email == payload.email)
    .with_for_update()
    .one_or_none()
)
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password.", headers={"WWW-Authenticate": "Bearer"})
    if user.mfa_enabled:
        return create_login_challenge(db, user)
    refresh, access, absolute_expiry = _issue(db, user)
    _set_cookie(response, refresh, absolute_expiry)
    return TokenResponse(access_token=access, expires_in=access_expires_in())

@router.post("/refresh", response_model=TokenResponse)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(COOKIE_NAME)

    if not raw:
        raise HTTPException(401, "Refresh session is missing.")

    session = (
        db.query(RefreshSession)
        .filter(RefreshSession.token_hash == hash_refresh_token(raw))
        .with_for_update()
        .one_or_none()
    )

    now = utc_now()

    if session is None:
        _clear_cookie(response)
        raise HTTPException(401, "Refresh session is invalid or expired.")

    # A previously rotated token was presented again.
    # Revoke every token belonging to this login session.
    if session.revoked_at is not None:
        (
            db.query(RefreshSession)
            .filter(RefreshSession.family_id == session.family_id)
            .filter(RefreshSession.revoked_at.is_(None))
            .update(
                {RefreshSession.revoked_at: now},
                synchronize_session=False,
            )
        )
        db.commit()
        _clear_cookie(response)
        raise HTTPException(401, "Refresh-token reuse detected. Please log in again.")

    absolute_expiry = session.absolute_expires_at
    last_seen = session.last_seen_at

    # Normalize timestamps returned without timezone information.
    if absolute_expiry.tzinfo is None:
        absolute_expiry = absolute_expiry.replace(tzinfo=timezone.utc)

    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)

    inactive = (
        now - last_seen
    ).total_seconds() > SESSION_INACTIVITY_DAYS * 86400

    expired = now >= absolute_expiry

    if expired or inactive or not session.user.is_active:
        (
            db.query(RefreshSession)
            .filter(RefreshSession.family_id == session.family_id)
            .filter(RefreshSession.revoked_at.is_(None))
            .update(
                {RefreshSession.revoked_at: now},
                synchronize_session=False,
            )
        )
        db.commit()
        _clear_cookie(response)
        raise HTTPException(401, "Refresh session expired. Please log in again.")

    # Rotate token while preserving the original family and expiry.
    session.revoked_at = now

    new_raw = new_refresh_token()

    db.add(
        RefreshSession(
            user_id=session.user_id,
            token_hash=hash_refresh_token(new_raw),
            expires_at=absolute_expiry,
            absolute_expires_at=absolute_expiry,
            last_seen_at=now,
            family_id=session.family_id,
        )
    )

    user_id = session.user_id
    db.commit()

    _set_cookie(response, new_raw, absolute_expiry)

    return TokenResponse(
        access_token=create_access_token(user_id, session.family_id),
        expires_in=access_expires_in(),
    )

@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    raw = request.cookies.get(COOKIE_NAME)

    if raw:
        session = (
            db.query(RefreshSession)
            .filter(
                RefreshSession.token_hash == hash_refresh_token(raw)
            )
            .one_or_none()
        )

        if session is not None and session.revoked_at is None:
            now = utc_now()

            (
                db.query(RefreshSession)
                .filter(
                    RefreshSession.family_id == session.family_id,
                    RefreshSession.revoked_at.is_(None),
                )
                .update(
                    {RefreshSession.revoked_at: now},
                    synchronize_session=False,
                )
            )

            db.commit()

    _clear_cookie(response)
    response.status_code = 204
    return response

@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return user

@router.patch("/me", response_model=UserResponse)
def update_me(payload: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    changes = payload.model_dump(exclude_unset=True)
    username = changes.get("username")
    if "username" in changes and username is None:
        raise HTTPException(422, "Username cannot be removed.")
    if conflict := _conflict(db, user.id, None, username):
        raise conflict
    account = db.get(User, user.id)
    for field, value in changes.items():
        setattr(account, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That username is already taken.")
    db.refresh(account)
    return account
