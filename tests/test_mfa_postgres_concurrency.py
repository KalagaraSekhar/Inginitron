
"""PostgreSQL concurrency tests for INGINITRON MFA.

These tests use independent SQLAlchemy sessions and real PostgreSQL
transactions. They never create, drop, or reset database tables.

Required environment variable:
    INITRON_TEST_DATABASE_URL

Expected disposable database:
    inginitron_migration_test
"""

import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pyotp
import pytest

from cryptography.fernet import Fernet
from fastapi import HTTPException, Response
from sqlalchemy import create_engine, delete, inspect, text
from sqlalchemy.orm import sessionmaker

from app.auth.mfa_routes import verify_mfa_login
from app.auth.mfa_schemas import MfaLoginVerifyRequest
from app.auth.mfa_service import (
    encrypt_totp_secret,
    hash_recovery_code,
    utc_now,
)
from app.auth.models import (
    MfaLoginChallenge,
    MfaRecoveryCode,
    RefreshSession,
    User,
)
from app.auth.security import hash_refresh_token


TEST_DATABASE_ENV = "INGINITRON_TEST_DATABASE_URL"
EXPECTED_DATABASE_NAME = "inginitron_migration_test"


@pytest.fixture(scope="module")
def postgres_factory():
    """Create independent sessions against the disposable PostgreSQL DB."""

    database_url = os.getenv(TEST_DATABASE_ENV)

    if not database_url:
        pytest.skip(f"{TEST_DATABASE_ENV} is not configured.")

    if not database_url.startswith("postgresql+psycopg://"):
        pytest.fail("Concurrency tests require PostgreSQL with psycopg.")

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=2,
        connect_args={"connect_timeout": 5},
    )

    try:
        with engine.connect() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if database_name != EXPECTED_DATABASE_NAME:
                pytest.fail(
                    "Refusing to run concurrency tests against "
                    f"database {database_name!r}. Expected "
                    f"{EXPECTED_DATABASE_NAME!r}."
                )

            required_tables = {
                "users",
                "mfa_login_challenges",
                "mfa_recovery_codes",
                "refresh_sessions",
            }

            existing_tables = set(inspect(connection).get_table_names())

            if not required_tables.issubset(existing_tables):
              pytest.fail("Required PostgreSQL tables are missing.")

            connection.execute(text("SELECT 1"))

        factory = sessionmaker(
            bind=engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

        yield factory

    finally:
        engine.dispose()


@pytest.fixture
def mfa_encryption_key(monkeypatch):
    """Provide a test-only encryption key shared by worker threads."""

    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setenv("MFA_ENCRYPTION_KEY", key)
    return key


@pytest.fixture
def mfa_account(postgres_factory, mfa_encryption_key):
    """Create one isolated MFA user and clean up only that user."""

    db = postgres_factory()

    user = User(
        email=f"mfa-race-{secrets.token_hex(8)}@example.test",
        password_hash="not-used-by-these-tests",
        role="user",
        is_active=True,
        mfa_enabled=True,
        mfa_secret_encrypted=encrypt_totp_secret(
            pyotp.random_base32()
        ),
        mfa_last_counter=None,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    user_id = user.id
    secret = pyotp.random_base32()

    # Store an encrypted secret for which we know the plaintext.
    user.mfa_secret_encrypted = encrypt_totp_secret(secret)
    db.commit()

    try:
        yield {
            "user_id": user_id,
            "secret": secret,
            "factory": postgres_factory,
        }

    finally:
        db.rollback()
        db.execute(
            delete(User).where(User.id == user_id)
        )
        db.commit()
        db.close()


def create_challenge(factory, user_id):
    """Create and commit an independent one-time MFA challenge."""

    raw_token = secrets.token_urlsafe(36)

    db = factory()
    try:
        challenge = MfaLoginChallenge(
            user_id=user_id,
            token_hash=hash_refresh_token(raw_token),
            expires_at=utc_now() + timedelta(minutes=5),
        )

        db.add(challenge)
        db.commit()

        return raw_token, challenge.id

    finally:
        db.close()


def run_concurrent_verifications(factory, challenge_tokens, code):
    """Submit two verification requests using independent DB sessions."""

    if len(challenge_tokens) != 2:
        raise ValueError("Exactly two challenge tokens are required.")

    barrier = Barrier(2)

    def submit(token):
        db = factory()
        response = Response()

        try:
            payload = MfaLoginVerifyRequest(
                challenge_token=token,
                code=code,
            )

            # Both workers start their verification at the same time.
            barrier.wait(timeout=10)

            result = verify_mfa_login(
                payload=payload,
                response=response,
                db=db,
            )

            return {
                "success": True,
                "status": 200,
                "result": result,
            }

        except HTTPException as exc:
            db.rollback()
            return {
                "success": False,
                "status": exc.status_code,
                "detail": exc.detail,
            }

        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(submit, token)
            for token in challenge_tokens
        ]

        return [future.result(timeout=30) for future in futures]


def count_active_sessions(factory, user_id):
    db = factory()
    try:
        return (
            db.query(RefreshSession)
            .filter(
                RefreshSession.user_id == user_id,
                RefreshSession.revoked_at.is_(None),
            )
            .count()
        )
    finally:
        db.close()


def count_consumed_challenges(factory, challenge_ids):
    db = factory()
    try:
        return (
            db.query(MfaLoginChallenge)
            .filter(
                MfaLoginChallenge.id.in_(challenge_ids),
                MfaLoginChallenge.consumed_at.isnot(None),
            )
            .count()
        )
    finally:
        db.close()


def test_postgres_totp_code_cannot_be_replayed_concurrently(mfa_account):
    """Only one challenge may accept the same TOTP counter."""

    factory = mfa_account["factory"]
    user_id = mfa_account["user_id"]
    secret = mfa_account["secret"]

    now = datetime.now(timezone.utc)
    totp = pyotp.TOTP(secret)

    counter = totp.timecode(now)
    code = totp.at(now)

    # Allow this counter once; the competing request must not reuse it.
    db = factory()
    try:
        user = db.query(User).filter(User.id == user_id).one()
        user.mfa_last_counter = counter - 1
        db.commit()
    finally:
        db.close()

    first_token, first_id = create_challenge(factory, user_id)
    second_token, second_id = create_challenge(factory, user_id)

    results = run_concurrent_verifications(
        factory,
        [first_token, second_token],
        code,
    )

    assert sum(result["success"] for result in results) == 1, results
    assert sum(result["status"] == 401 for result in results) == 1

    db = factory()
    try:
        user = db.query(User).filter(User.id == user_id).one()
        assert user.mfa_last_counter == counter
    finally:
        db.close()

    assert count_active_sessions(factory, user_id) == 1
    assert count_consumed_challenges(
        factory, [first_id, second_id]
    ) == 1


def test_postgres_recovery_code_cannot_be_reused_concurrently(mfa_account):
    """Only one request may consume a recovery code."""

    factory = mfa_account["factory"]
    user_id = mfa_account["user_id"]

    recovery_code = secrets.token_urlsafe(12)

    db = factory()
    try:
        db.add(
            MfaRecoveryCode(
                user_id=user_id,
                code_hash=hash_recovery_code(recovery_code),
            )
        )
        db.commit()
    finally:
        db.close()

    first_token, first_id = create_challenge(factory, user_id)
    second_token, second_id = create_challenge(factory, user_id)

    results = run_concurrent_verifications(
        factory,
        [first_token, second_token],
        recovery_code,
    )

    assert sum(result["success"] for result in results) == 1, results
    assert sum(result["status"] == 401 for result in results) == 1

    db = factory()
    try:
        stored_code = (
            db.query(MfaRecoveryCode)
            .filter(
                MfaRecoveryCode.user_id == user_id,
                MfaRecoveryCode.code_hash
                == hash_recovery_code(recovery_code),
            )
            .one()
        )

        assert stored_code.used_at is not None

    finally:
        db.close()

    assert count_active_sessions(factory, user_id) == 1
    assert count_consumed_challenges(
        factory, [first_id, second_id]
    ) == 1


def test_postgres_mfa_challenge_cannot_be_used_concurrently(mfa_account):
    """A single challenge must create at most one login session."""

    factory = mfa_account["factory"]
    user_id = mfa_account["user_id"]
    secret = mfa_account["secret"]

    now = datetime.now(timezone.utc)
    code = pyotp.TOTP(secret).at(now)
    counter = pyotp.TOTP(secret).timecode(now)

    db = factory()
    try:
        user = db.query(User).filter(User.id == user_id).one()
        user.mfa_last_counter = counter - 1
        db.commit()
    finally:
        db.close()

    challenge_token, challenge_id = create_challenge(
        factory, user_id
    )

    results = run_concurrent_verifications(
        factory,
        [challenge_token, challenge_token],
        code,
    )

    assert sum(result["success"] for result in results) == 1, results
    assert sum(result["status"] == 401 for result in results) == 1

    assert count_active_sessions(factory, user_id) == 1
    assert count_consumed_challenges(
        factory, [challenge_id]
    ) == 1


def test_postgres_mfa_disable_racing_with_login_verification(mfa_account):
    """MFA disable and login verification must leave no active session.

    The user-row lock serializes the operations:
    - If disable wins, verification must fail.
    - If verification wins, disable must revoke its new session.
    """

    factory = mfa_account["factory"]
    user_id = mfa_account["user_id"]
    secret = mfa_account["secret"]

    # Prepare a valid TOTP code and make its counter acceptable.
    now = datetime.now(timezone.utc)
    totp = pyotp.TOTP(secret)
    code = totp.at(now)
    counter = totp.timecode(now)

    db = factory()
    try:
        user = db.query(User).filter(User.id == user_id).one()
        user.mfa_last_counter = counter - 1
        db.commit()
    finally:
        db.close()

    challenge_token, challenge_id = create_challenge(
        factory, user_id
    )

    # The test user needs a password hash accepted by disable_mfa.
    from app.auth.security import hash_password
    from app.auth.mfa_routes import disable_mfa
    from app.auth.mfa_schemas import MfaDisableRequest

    db = factory()
    try:
        user = db.query(User).filter(User.id == user_id).one()
        user.password_hash = hash_password("RaceTestPassword!2026")
        db.commit()
    finally:
        db.close()

    barrier = Barrier(2)

    def verify_login():
        db = factory()
        try:
            barrier.wait(timeout=10)
            try:
                result = verify_mfa_login(
                    payload=MfaLoginVerifyRequest(
                        challenge_token=challenge_token,
                        code=code,
                    ),
                    response=Response(),
                    db=db,
                )
                return {"success": True, "result": result}
            except HTTPException as exc:
                db.rollback()
                return {"success": False, "status": exc.status_code}
        finally:
            db.close()

    def disable_mfa_operation():
        db = factory()
        try:
            barrier.wait(timeout=10)
            try:
                result = disable_mfa(
                    payload=MfaDisableRequest(
                        password="RaceTestPassword!2026",
                        code=code,
                    ),
                    response=Response(),
                    user=db.query(User).filter(
                        User.id == user_id
                    ).one(),
                    db=db,
                )
                return {"success": True, "result": result}
            except HTTPException as exc:
                db.rollback()
                return {"success": False, "status": exc.status_code}
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        login_future = executor.submit(verify_login)
        disable_future = executor.submit(disable_mfa_operation)

        login_result = login_future.result(timeout=60)
        disable_result = disable_future.result(timeout=60)

    # Disable must succeed.
    assert disable_result["success"], disable_result

    # If login won the lock first, disable must revoke its session.
    # If disable won first, login verification must fail.
    assert login_result["success"] or login_result["status"] == 401

    db = factory()
    try:
        user = db.query(User).filter(User.id == user_id).one()

        assert user.mfa_enabled is False
        assert user.mfa_secret_encrypted is None
        assert user.mfa_pending_secret_encrypted is None

        active_sessions = (
            db.query(RefreshSession)
            .filter(
                RefreshSession.user_id == user_id,
                RefreshSession.revoked_at.is_(None),
            )
            .count()
        )
        assert active_sessions == 0

        challenge = (
            db.query(MfaLoginChallenge)
            .filter(MfaLoginChallenge.id == challenge_id)
            .one()
        )
        assert challenge.consumed_at is not None

    finally:
        db.close()
