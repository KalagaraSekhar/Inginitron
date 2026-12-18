import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.auth.database import Base, get_db
from app.auth.config import COOKIE_NAME
from app.desktop_api import app
from datetime import timedelta

from app.auth.models import RefreshSession, utc_now
from app.auth.security import hash_refresh_token

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "unit-test-secret-key-long-enough-for-hs256-123456")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)
    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()

def register(c):
    return c.post("/api/auth/register", json={"email": "sekhar@example.com", "password": "StrongPassphrase!2026"})

def login(c):
    return c.post("/api/auth/login", json={"email": "sekhar@example.com", "password": "StrongPassphrase!2026"})

def test_register_and_duplicate(client):
    assert register(client).status_code == 201
    assert register(client).status_code == 409

def test_registration_password_minimum(client):
    assert client.post("/api/auth/register", json={"email": "a@example.com", "password": "short"}).status_code == 422

def test_login_and_me(client):
    assert register(client).status_code == 201
    response = login(client)
    assert response.status_code == 200
    assert response.cookies.get(COOKIE_NAME)
    token = response.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "sekhar@example.com"

def test_bad_password_rejected(client):
    register(client)
    r = client.post("/api/auth/login", json={"email": "sekhar@example.com", "password": "WrongPassword!2026"})
    assert r.status_code == 401

def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401

def test_refresh_rotates_cookie_and_logout_revokes(client):
    register(client)
    first = login(client)
    old = first.cookies.get(COOKIE_NAME)
    second = client.post("/api/auth/refresh")
    assert second.status_code == 200
    new = second.cookies.get(COOKIE_NAME)
    assert new and new != old
    assert client.post("/api/auth/logout").status_code == 204
    assert client.post("/api/auth/refresh").status_code == 401

def _get_test_db(client):
    override = client.app.dependency_overrides[get_db]
    generator = override()
    db = next(generator)
    return generator, db


def test_logout_invalidates_existing_access_token(client):
    register(client)
    response = login(client)

    access_token = response.json()["access_token"]

    assert client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    ).status_code == 200

    assert client.post("/api/auth/logout").status_code == 204

    assert client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    ).status_code == 401


def test_access_rejected_after_inactivity_limit(client):
    register(client)
    response = login(client)

    access_token = response.json()["access_token"]
    raw_refresh = response.cookies.get(COOKIE_NAME)

    generator, db = _get_test_db(client)

    try:
        session = (
            db.query(RefreshSession)
            .filter(
                RefreshSession.token_hash == hash_refresh_token(raw_refresh)
            )
            .one()
        )

        session.last_seen_at = utc_now() - timedelta(days=8)
        db.commit()
    finally:
        generator.close()

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 401


def test_access_rejected_after_absolute_session_expiry(client):
    register(client)
    response = login(client)

    access_token = response.json()["access_token"]
    raw_refresh = response.cookies.get(COOKIE_NAME)

    generator, db = _get_test_db(client)

    try:
        session = (
            db.query(RefreshSession)
            .filter(
                RefreshSession.token_hash == hash_refresh_token(raw_refresh)
            )
            .one()
        )

        session.absolute_expires_at = utc_now() - timedelta(seconds=1)
        db.commit()
    finally:
        generator.close()

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 401


def test_refresh_token_reuse_revokes_entire_family(client):
    register(client)

    first = login(client)
    old_refresh = first.cookies.get(COOKIE_NAME)
    access_token = first.json()["access_token"]

    second = client.post("/api/auth/refresh")

    assert second.status_code == 200

    # Re-present the already rotated refresh token.
    client.cookies.set(COOKIE_NAME, old_refresh, path="/api/auth")

    reuse = client.post("/api/auth/refresh")

    assert reuse.status_code == 401

    # The access token issued before reuse detection must also fail.
    protected = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert protected.status_code == 401