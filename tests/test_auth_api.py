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
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "unit-test-secret-key-long-enough-for-hs256-123456",
    )
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")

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
        with TestClient(app) as c:
            yield c
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override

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

def test_cors_preflight_allows_configured_local_frontend(client):
    response = client.options(
        "/api/auth/refresh",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"


def test_cors_preflight_does_not_allow_untrusted_origin(client):
    response = client.options(
        "/api/auth/refresh",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_refresh_cookie_is_http_only_and_scoped_to_auth_routes(client):
    assert register(client).status_code == 201

    response = login(client)

    assert response.status_code == 200
    set_cookie = response.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "path=/api/auth" in set_cookie
    assert "samesite=strict" in set_cookie


def test_cross_site_cookie_refresh_rejects_untrusted_origin(client, monkeypatch):
    monkeypatch.setattr("app.desktop_api.COOKIE_SAMESITE", "none")
    client.cookies.set(COOKIE_NAME, "dummy-refresh-cookie", path="/api/auth")

    response = client.post(
        "/api/auth/refresh",
        headers={"Origin": "https://untrusted.example"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Request origin is not allowed."


def test_cross_site_cookie_refresh_allows_configured_origin_to_reach_auth(client, monkeypatch):
    monkeypatch.setattr("app.desktop_api.COOKIE_SAMESITE", "none")
    client.cookies.set(COOKIE_NAME, "dummy-refresh-cookie", path="/api/auth")

    response = client.post(
        "/api/auth/refresh",
        headers={"Origin": "http://localhost:5173"},
    )

    # The origin guard allows this request through; the dummy token is then
    # rejected by the normal refresh-token validation.
    assert response.status_code == 401
