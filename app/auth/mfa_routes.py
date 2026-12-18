"""MFA endpoints. Include this router alongside the existing auth router."""
import secrets
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import update
from sqlalchemy.orm import Session
from app.auth.models import RefreshSession

from app.auth.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.mfa_schemas import (
    MfaChallengeResponse, MfaConfirmRequest, MfaDisableRequest,
    MfaEnabledResponse, MfaEnrollRequest, MfaEnrollmentResponse,
    MfaLoginVerifyRequest, MfaStatusResponse,
)
from app.auth.mfa_service import (
    decrypt_totp_secret, encrypt_totp_secret, generate_totp_secret,
    hash_recovery_code, matching_totp_counter, new_recovery_codes,
    provisioning_uri, utc_now,
)
from app.auth.models import MfaLoginChallenge, MfaRecoveryCode, User
from app.auth.security import hash_refresh_token, verify_password

router = APIRouter(prefix="/api/auth/mfa", tags=["authentication", "MFA"])
CHALLENGE_SECONDS = 300
MAX_CHALLENGE_ATTEMPTS = 5


def _verify_totp_and_advance(user: User, code: str) -> bool:
    if not user.mfa_secret_encrypted:
        return False
    counter = matching_totp_counter(decrypt_totp_secret(user.mfa_secret_encrypted), code)
    if counter is None or (user.mfa_last_counter is not None and counter <= user.mfa_last_counter):
        return False
    user.mfa_last_counter = counter
    return True


def _consume_recovery_code(db: Session, user_id: str, code: str) -> bool:
    result = db.execute(
        update(MfaRecoveryCode)
        .where(
            MfaRecoveryCode.user_id == user_id,
            MfaRecoveryCode.code_hash == hash_recovery_code(code),
            MfaRecoveryCode.used_at.is_(None),
        )
        .values(used_at=utc_now())
    )
    return result.rowcount == 1


@router.post("/enroll", response_model=MfaEnrollmentResponse)
def begin_enrollment(payload: MfaEnrollRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = db.query(User).filter(User.id == user.id).with_for_update().one()
    if not verify_password(payload.password, account.password_hash):
        raise HTTPException(401, "Password verification failed.")
    if account.mfa_enabled:
        raise HTTPException(409, "MFA is already enabled.")
    secret = generate_totp_secret()
    account.mfa_pending_secret_encrypted = encrypt_totp_secret(secret)
    db.commit()
    return MfaEnrollmentResponse(secret=secret, otpauth_uri=provisioning_uri(secret, account.email))


@router.post("/confirm", response_model=MfaEnabledResponse)
def confirm_enrollment(payload: MfaConfirmRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = db.query(User).filter(User.id == user.id).with_for_update().one()
    if account.mfa_enabled:
        raise HTTPException(409, "MFA is already enabled.")
    if not account.mfa_pending_secret_encrypted:
        raise HTTPException(400, "Start MFA enrollment before confirming it.")
    secret = decrypt_totp_secret(account.mfa_pending_secret_encrypted)
    counter = matching_totp_counter(secret, payload.code)
    if counter is None:
        raise HTTPException(400, "Invalid authenticator code.")
    account.mfa_secret_encrypted = account.mfa_pending_secret_encrypted
    account.mfa_pending_secret_encrypted = None
    account.mfa_last_counter = counter
    account.mfa_enabled = True
    codes = new_recovery_codes()
    for code in codes:
        db.add(MfaRecoveryCode(user_id=account.id, code_hash=hash_recovery_code(code)))
    db.commit()
    return MfaEnabledResponse(enabled=True, recovery_codes=codes)


@router.get("/status", response_model=MfaStatusResponse)
def mfa_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    remaining = db.query(MfaRecoveryCode).filter(
        MfaRecoveryCode.user_id == user.id, MfaRecoveryCode.used_at.is_(None)
    ).count()
    return MfaStatusResponse(enabled=bool(user.mfa_enabled), remaining_recovery_codes=remaining)


@router.post("/disable", status_code=204)
def disable_mfa(
    payload: MfaDisableRequest,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = (
        db.query(User)
        .filter(User.id == user.id)
        .with_for_update()
        .one()
    )

    if not verify_password(payload.password, account.password_hash):
        raise HTTPException(401, "Password verification failed.")

    if not account.mfa_enabled:
        raise HTTPException(409, "MFA is not enabled.")

    valid = _verify_totp_and_advance(account, payload.code)

    if not valid:
        valid = _consume_recovery_code(db, account.id, payload.code)

    if not valid:
        db.rollback()
        raise HTTPException(
            400,
            "Invalid or already-used authenticator/recovery code.",
        )

    now = utc_now()

    account.mfa_enabled = False
    account.mfa_secret_encrypted = None
    account.mfa_pending_secret_encrypted = None
    account.mfa_last_counter = None

    # Invalidate unused recovery codes.
    db.query(MfaRecoveryCode).filter(
        MfaRecoveryCode.user_id == account.id,
        MfaRecoveryCode.used_at.is_(None),
    ).update(
        {"used_at": now},
        synchronize_session=False,
    )

    # Invalidate all outstanding MFA login challenges.
    db.query(MfaLoginChallenge).filter(
        MfaLoginChallenge.user_id == account.id,
        MfaLoginChallenge.consumed_at.is_(None),
    ).update(
        {"consumed_at": now},
        synchronize_session=False,
    )

    # Revoke every active refresh-session family for this account.
    db.query(RefreshSession).filter(
        RefreshSession.user_id == account.id,
        RefreshSession.revoked_at.is_(None),
    ).update(
        {"revoked_at": now},
        synchronize_session=False,
    )

    db.commit()

    # The current session has also been revoked.
    from app.auth.routes import _clear_cookie
    _clear_cookie(response)

    response.status_code = 204
    return response


@router.post("/verify-login")
def verify_mfa_login(
    payload: MfaLoginVerifyRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    token_hash = hash_refresh_token(payload.challenge_token)

    # Initial lookup only identifies the user.
    # We deliberately do not lock the challenge yet.
    challenge_user_id = (
        db.query(MfaLoginChallenge.user_id)
        .filter(MfaLoginChallenge.token_hash == token_hash)
        .scalar()
    )

    if challenge_user_id is None:
        raise HTTPException(
            401,
            "MFA challenge is invalid or already used.",
        )

    # Always acquire locks in this order:
    # 1. User
    # 2. Challenge
    account = (
        db.query(User)
        .filter(User.id == challenge_user_id)
        .with_for_update()
        .one_or_none()
    )

    challenge = (
        db.query(MfaLoginChallenge)
        .filter(MfaLoginChallenge.token_hash == token_hash)
        .with_for_update()
        .one_or_none()
    )

    now = utc_now()

    if challenge is None or challenge.consumed_at is not None:
        raise HTTPException(
            401,
            "MFA challenge is invalid or already used.",
        )

    expires = challenge.expires_at

    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)

    if (
        now >= expires
        or challenge.failed_attempts >= MAX_CHALLENGE_ATTEMPTS
    ):
        challenge.consumed_at = now
        db.commit()

        raise HTTPException(
            401,
            "MFA challenge expired. Please log in again.",
        )

    if (
        account is None
        or not account.is_active
        or not account.mfa_enabled
    ):
        challenge.consumed_at = now
        db.commit()

        raise HTTPException(401, "MFA challenge is invalid.")

    # Verify TOTP first, then try a one-time recovery code.
    valid = _verify_totp_and_advance(account, payload.code)

    if not valid:
        valid = _consume_recovery_code(
            db,
            account.id,
            payload.code,
        )

    if not valid:
        challenge.failed_attempts += 1

        if challenge.failed_attempts >= MAX_CHALLENGE_ATTEMPTS:
            challenge.consumed_at = now

        db.commit()

        raise HTTPException(
            401,
            "Invalid authenticator or recovery code.",
        )

    # Consume challenge and issue the session in ONE transaction.
    challenge.consumed_at = now

    from app.auth.routes import _issue, _set_cookie
    from app.auth.security import access_expires_in

    try:
        refresh, access, absolute_expiry = _issue(
            db,
            account,
            commit=False,
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    _set_cookie(response, refresh, absolute_expiry)

    return {
        "access_token": access,
        "token_type": "bearer",
        "expires_in": access_expires_in(),
    }
    # Lazy import prevents a circular import with routes.py.
    from app.auth.routes import _issue, _set_cookie
    from app.auth.security import access_expires_in
    refresh, access, absolute_expiry = _issue(db, account)
    _set_cookie(response, refresh, absolute_expiry)
    return {"access_token": access, "token_type": "bearer", "expires_in": access_expires_in()}


def create_login_challenge(db: Session, user: User) -> MfaChallengeResponse:
    raw = secrets.token_urlsafe(36)
    db.add(MfaLoginChallenge(
        user_id=user.id,
        token_hash=hash_refresh_token(raw),
        expires_at=utc_now() + timedelta(seconds=CHALLENGE_SECONDS),
    ))
    db.commit()
    return MfaChallengeResponse(challenge_token=raw, expires_in=CHALLENGE_SECONDS)
