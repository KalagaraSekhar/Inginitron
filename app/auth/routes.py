from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from datetime import timezone
from app.auth.config import COOKIE_NAME, COOKIE_SECURE, COOKIE_SAMESITE, cookie_options
from app.auth.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import RefreshSession, User, utc_now
from app.auth.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.auth.security import (access_expires_in, create_access_token, hash_password,
    hash_refresh_token, new_refresh_token, refresh_expiry, verify_password)

router = APIRouter(prefix="/api/auth", tags=["authentication"])

def _set_cookie(response: Response, token: str):
    response.set_cookie(COOKIE_NAME, token, max_age=30 * 24 * 3600, **cookie_options())

def _clear_cookie(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/api/auth", httponly=True,
                           secure=COOKIE_SECURE, samesite=COOKIE_SAMESITE)

def _issue(db: Session, user: User):
    raw = new_refresh_token()
    db.add(RefreshSession(user_id=user.id, token_hash=hash_refresh_token(raw), expires_at=refresh_expiry()))
    db.commit()
    return raw, create_access_token(user.id)

@router.post("/register", response_model=UserResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    user = User(email=payload.email, password_hash=hash_password(payload.password), role="user", is_active=True)
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.")
    return user

@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password.", headers={"WWW-Authenticate": "Bearer"})
    refresh, access = _issue(db, user)
    _set_cookie(response, refresh)
    return TokenResponse(access_token=access, expires_in=access_expires_in())

@router.post("/refresh", response_model=TokenResponse)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(COOKIE_NAME)
    if not raw:
        raise HTTPException(401, "Refresh session is missing.")
    session = (db.query(RefreshSession)
        .filter(RefreshSession.token_hash == hash_refresh_token(raw))
        .with_for_update().one_or_none())
    now = utc_now()
    expires_at = session.expires_at if session is not None else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if session is None or session.revoked_at is not None or expires_at <= now or not session.user.is_active:
        _clear_cookie(response)
        raise HTTPException(401, "Refresh session is invalid or expired.")
    session.revoked_at = now
    new_raw = new_refresh_token()
    db.add(RefreshSession(user_id=session.user_id, token_hash=hash_refresh_token(new_raw), expires_at=refresh_expiry()))
    user_id = session.user_id
    db.commit()
    _set_cookie(response, new_raw)
    return TokenResponse(access_token=create_access_token(user_id), expires_in=access_expires_in())

@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(COOKIE_NAME)
    if raw:
        session = db.query(RefreshSession).filter(RefreshSession.token_hash == hash_refresh_token(raw)).one_or_none()
        if session is not None and session.revoked_at is None:
            session.revoked_at = utc_now()
            db.commit()
    _clear_cookie(response)
    response.status_code = 204
    return response

@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return user
