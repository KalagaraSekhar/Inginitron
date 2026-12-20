
from datetime import timedelta

import pyotp
import pytest

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.config import COOKIE_NAME
from app.auth.database import Base, get_db
from app.auth.mfa_service import decrypt_totp_secret, utc_now
from app.auth.models import MfaLoginChallenge, MfaRecoveryCode, User
from app.auth.security import hash_refresh_token
from app.desktop_api import app


EMAIL = "mfa-test@example.com"
PASSWORD = "StrongPassphrase!2026"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "unit-test-secret-key-long-enough-for-hs256-123456",
    )
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")
    monkeypatch.setenv("MFA_ENCRYPTION_KEY", Fernet.generate_key().decode())

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    Base.metadata.create_all(engine)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override

        Base.metadata.drop_all(engine)
        engine.dispose()


def register(client):
    return client.post(
        "/api/auth/register",
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
    )


def login(client):
    return client.post(
        "/api/auth/login",
        json={
            "email": EMAIL,
            "password": PASSWORD,
        },
    )


def authenticated_headers(client):
    response = login(client)
    assert response.status_code == 200

    token = response.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


def begin_mfa_enrollment(client):
    headers = authenticated_headers(client)

    response = client.post(
        "/api/auth/mfa/enroll",
        headers=headers,
        json={"password": PASSWORD},
    )

    assert response.status_code == 200

    return headers, response.json()


def confirm_mfa_enrollment(client, headers, secret):
    code = pyotp.TOTP(secret).now()

    response = client.post(
        "/api/auth/mfa/confirm",
        headers=headers,
        json={"code": code},
    )

    return response, code


def get_test_db(client):
    override = client.app.dependency_overrides[get_db]
    generator = override()
    db = next(generator)
    return generator, db


def test_mfa_status_disabled_by_default(client):
    assert register(client).status_code == 201

    headers = authenticated_headers(client)

    response = client.get(
        "/api/auth/mfa/status",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "enabled": False,
        "remaining_recovery_codes": 0,
    }


def test_enrollment_requires_authentication(client):
    assert register(client).status_code == 201

    response = client.post(
        "/api/auth/mfa/enroll",
        json={"password": PASSWORD},
    )

    assert response.status_code == 401


def test_enrollment_rejects_wrong_password(client):
    assert register(client).status_code == 201

    headers = authenticated_headers(client)

    response = client.post(
        "/api/auth/mfa/enroll",
        headers=headers,
        json={"password": "WrongPassword!2026"},
    )

    assert response.status_code == 401


def test_enrollment_starts_with_valid_password(client):
    assert register(client).status_code == 201

    headers, data = begin_mfa_enrollment(client)

    assert data["secret"]
    assert data["otpauth_uri"].startswith("otpauth://totp/")
    assert data["message"]


def test_enrollment_secret_is_encrypted_in_database(client):
    assert register(client).status_code == 201

    headers, data = begin_mfa_enrollment(client)

    generator, db = get_test_db(client)

    try:
        user = db.query(User).filter(User.email == EMAIL).one()

        assert user.mfa_pending_secret_encrypted is not None
        assert user.mfa_pending_secret_encrypted != data["secret"]

        assert (
            decrypt_totp_secret(user.mfa_pending_secret_encrypted)
            == data["secret"]
        )
    finally:
        generator.close()


def test_confirmation_rejects_invalid_totp(client):
    assert register(client).status_code == 201

    headers, _ = begin_mfa_enrollment(client)

    response = client.post(
        "/api/auth/mfa/confirm",
        headers=headers,
        json={"code": "000000"},
    )

    assert response.status_code == 400


def test_confirmation_requires_enrollment(client):
    assert register(client).status_code == 201

    headers = authenticated_headers(client)

    response = client.post(
        "/api/auth/mfa/confirm",
        headers=headers,
        json={"code": "123456"},
    )

    assert response.status_code == 400


def test_valid_confirmation_enables_mfa_and_generates_recovery_codes(client):
    assert register(client).status_code == 201

    headers, enrollment = begin_mfa_enrollment(client)

    response, _ = confirm_mfa_enrollment(
        client,
        headers,
        enrollment["secret"],
    )

    assert response.status_code == 200

    data = response.json()

    assert data["enabled"] is True
    assert len(data["recovery_codes"]) == 10
    assert len(set(data["recovery_codes"])) == 10

    status = client.get(
        "/api/auth/mfa/status",
        headers=headers,
    )

    assert status.status_code == 200
    assert status.json()["enabled"] is True
    assert status.json()["remaining_recovery_codes"] == 10


def test_mfa_login_returns_challenge_without_access_token(client):
    assert register(client).status_code == 201

    headers, enrollment = begin_mfa_enrollment(client)

    confirmation, _ = confirm_mfa_enrollment(
        client,
        headers,
        enrollment["secret"],
    )

    assert confirmation.status_code == 200

    # Clear the previous refresh cookie before testing a new login.
    client.cookies.clear()

    response = login(client)

    assert response.status_code == 200

    data = response.json()

    assert data["mfa_required"] is True
    assert data["challenge_token"]
    assert data["expires_in"] == 300

    assert "access_token" not in data
    assert response.cookies.get(COOKIE_NAME) is None


def test_mfa_login_rejects_invalid_code(client):
    assert register(client).status_code == 201

    headers, enrollment = begin_mfa_enrollment(client)

    confirmation, _ = confirm_mfa_enrollment(
        client,
        headers,
        enrollment["secret"],
    )

    assert confirmation.status_code == 200

    client.cookies.clear()

    challenge = login(client).json()["challenge_token"]

    response = client.post(
        "/api/auth/mfa/verify-login",
        json={
            "challenge_token": challenge,
            "code": "000000",
        },
    )

    assert response.status_code == 401


def test_mfa_challenge_expires(client):
    assert register(client).status_code == 201

    headers, enrollment = begin_mfa_enrollment(client)

    confirmation, _ = confirm_mfa_enrollment(
        client,
        headers,
        enrollment["secret"],
    )

    assert confirmation.status_code == 200

    client.cookies.clear()

    challenge_token = login(client).json()["challenge_token"]

    generator, db = get_test_db(client)

    try:
        challenge = (
            db.query(MfaLoginChallenge)
            .filter(
                MfaLoginChallenge.token_hash
                == hash_refresh_token(challenge_token)
            )
            .one()
        )

        challenge.expires_at = utc_now() - timedelta(seconds=1)
        db.commit()
    finally:
        generator.close()

    response = client.post(
        "/api/auth/mfa/verify-login",
        json={
            "challenge_token": challenge_token,
            "code": "000000",
        },
    )

    assert response.status_code == 401


def test_mfa_challenge_locks_after_five_failed_attempts(client):
    assert register(client).status_code == 201

    headers, enrollment = begin_mfa_enrollment(client)

    confirmation, _ = confirm_mfa_enrollment(
        client,
        headers,
        enrollment["secret"],
    )

    assert confirmation.status_code == 200

    client.cookies.clear()

    challenge_token = login(client).json()["challenge_token"]

    for attempt in range(5):
        response = client.post(
            "/api/auth/mfa/verify-login",
            json={
                "challenge_token": challenge_token,
                "code": "000000",
            },
        )

        assert response.status_code == 401

    response = client.post(
        "/api/auth/mfa/verify-login",
        json={
            "challenge_token": challenge_token,
            "code": "000000",
        },
    )

    assert response.status_code == 401


def test_recovery_code_is_consumed_once(client):
    assert register(client).status_code == 201

    headers, enrollment = begin_mfa_enrollment(client)

    confirmation, _ = confirm_mfa_enrollment(
        client,
        headers,
        enrollment["secret"],
    )

    assert confirmation.status_code == 200

    recovery_code = confirmation.json()["recovery_codes"][0]

    generator, db = get_test_db(client)

    try:
        user = db.query(User).filter(User.email == EMAIL).one()

        from app.auth.mfa_service import hash_recovery_code

        stored_code = (
            db.query(MfaRecoveryCode)
            .filter(
                MfaRecoveryCode.user_id == user.id,
                MfaRecoveryCode.code_hash
                == hash_recovery_code(recovery_code),
            )
            .one()
        )

        assert stored_code.used_at is None
    finally:
        generator.close()

    # Use the recovery code for MFA login.
    client.cookies.clear()

    challenge_token = login(client).json()["challenge_token"]

    response = client.post(
        "/api/auth/mfa/verify-login",
        json={
            "challenge_token": challenge_token,
            "code": recovery_code,
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"]

    # A consumed recovery code cannot be used again.
    client.cookies.clear()

    second_challenge = login(client).json()["challenge_token"]

    response = client.post(
        "/api/auth/mfa/verify-login",
        json={
            "challenge_token": second_challenge,
            "code": recovery_code,
        },
    )

    assert response.status_code == 401


def test_disable_mfa_rejects_wrong_password(client):
    assert register(client).status_code == 201

    headers, enrollment = begin_mfa_enrollment(client)

    confirmation, _ = confirm_mfa_enrollment(
        client,
        headers,
        enrollment["secret"],
    )

    assert confirmation.status_code == 200

    generator, db = get_test_db(client)

    try:
        user = db.query(User).filter(User.email == EMAIL).one()
        secret = decrypt_totp_secret(user.mfa_secret_encrypted)
    finally:
        generator.close()

    response = client.post(
        "/api/auth/mfa/disable",
        headers=headers,
        json={
            "password": "WrongPassword!2026",
            "code": pyotp.TOTP(secret).now(),
        },
    )

    assert response.status_code == 401


def test_disable_mfa_with_valid_credentials(client):
    assert register(client).status_code == 201

    headers, enrollment = begin_mfa_enrollment(client)

    confirmation, _ = confirm_mfa_enrollment(
        client,
        headers,
        enrollment["secret"],
    )

    assert confirmation.status_code == 200

    generator, db = get_test_db(client)

    try:
        user = db.query(User).filter(User.email == EMAIL).one()
        secret = decrypt_totp_secret(user.mfa_secret_encrypted)

        # Use a fresh time-step for the disable operation.
        user.mfa_last_counter = -1
        db.commit()
    finally:
        generator.close()

    response = client.post(
        "/api/auth/mfa/disable",
        headers=headers,
        json={
            "password": PASSWORD,
            "code": pyotp.TOTP(secret).now(),
        },
    )

    assert response.status_code == 204

    # The previous session must be invalidated after disabling MFA.
    status = client.get(
        "/api/auth/mfa/status",
        headers=headers,
    )

    assert status.status_code == 401

    # Log in again using the password because MFA is now disabled.
    login_response = login(client)

    assert login_response.status_code == 200
    new_headers = {
        "Authorization": f"Bearer {login_response.json()['access_token']}"
    }

    # Verify MFA is disabled using the new authenticated session.
    status = client.get(
        "/api/auth/mfa/status",
        headers=new_headers,
    )

    assert status.status_code == 200
    assert status.json()["enabled"] is False
    assert status.json()["remaining_recovery_codes"] == 0
