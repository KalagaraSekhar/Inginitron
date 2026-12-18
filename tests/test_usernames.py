"""Username identity: registration, profile updates and the account migration."""
import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text

from tests.test_auth_api import client  # noqa: F401  (shared fixture)

PASSWORD = "StrongPassphrase!2026"


def register(c, email="maya@example.com", password=PASSWORD, **extra):
    return c.post("/api/auth/register", json={"email": email, "password": password, **extra})


def headers(c, email="maya@example.com"):
    token = c.post("/api/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_username_is_saved_and_returned(client):
    created = register(client, username="Maya_Dev", full_name="  Maya   Rao ")
    assert created.status_code == 201
    assert created.json()["username"] == "maya_dev"
    me = client.get("/api/auth/me", headers=headers(client)).json()
    assert (me["username"], me["full_name"], me["email"]) == ("maya_dev", "Maya Rao", "maya@example.com")
    assert "password_hash" not in me


def test_older_clients_can_register_without_a_username(client):
    created = register(client)
    assert created.status_code == 201
    assert created.json()["username"].startswith("user-")


@pytest.mark.parametrize("username", ["ab", "1maya", "-maya", "maya rao", "maya@x", "a" * 31, "मायाराव"])
def test_invalid_usernames_are_rejected(client, username):
    assert register(client, username=username).status_code == 422


def test_duplicate_errors_name_the_field(client):
    register(client, username="maya")
    email = register(client, username="other")
    assert (email.status_code, email.json()["detail"]) == (409, "An account with this email already exists.")
    name = register(client, email="other@example.com", username="MAYA")
    assert (name.status_code, name.json()["detail"]) == (409, "That username is already taken.")


@pytest.mark.parametrize("password", ["my-maya-secret-1", "aaaaaaaaaaaaaa"])
def test_guessable_passwords_are_rejected(client, password):
    assert register(client, username="maya", password=password).status_code == 422


def test_profile_update_changes_only_what_is_sent(client):
    register(client, username="maya", full_name="Maya Rao")
    auth = headers(client)
    assert client.patch("/api/auth/me", headers=auth, json={"username": "maya2"}).json()["full_name"] == "Maya Rao"
    cleared = client.patch("/api/auth/me", headers=auth, json={"full_name": " "}).json()
    assert (cleared["username"], cleared["full_name"]) == ("maya2", None)


def test_profile_update_is_protected(client):
    register(client, username="maya")
    register(client, email="other@example.com", username="other")
    auth = headers(client)
    assert client.patch("/api/auth/me", json={"username": "x-men"}).status_code == 401
    assert client.patch("/api/auth/me", headers=auth, json={"username": "other"}).status_code == 409
    assert client.patch("/api/auth/me", headers=auth, json={"username": None}).status_code == 422
    # Role, email and status are not part of the profile and cannot be changed here.
    changed = client.patch("/api/auth/me", headers=auth, json={"username": "maya", "role": "admin", "email": "a@b.co"}).json()
    assert (changed["role"], changed["email"]) == ("user", "maya@example.com")


def load_migration():
    path = Path(__file__).parents[1] / "migrations/versions/20261216_0007_usernames.py"
    spec = importlib.util.spec_from_file_location("usernames_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_migration_gives_existing_accounts_unique_usernames():
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    from app.auth.usernames import normalize_username

    migration = load_migration()
    engine = create_engine("sqlite://")
    emails = ["maya@example.com", "maya@other.com", "42@example.com", "x@example.com", "a.b+tag@example.com", "n" * 60 + "@example.com"]
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY, email VARCHAR(320) NOT NULL, "
                                "password_hash VARCHAR(512) NOT NULL, created_at DATETIME)"))
        for index, email in enumerate(emails):
            connection.execute(text("INSERT INTO users VALUES (:i, :e, 'hash', :d)"),
                               {"i": str(index), "e": email, "d": f"2026-01-0{index + 1}"})
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        rows = connection.execute(text("SELECT email, username, password_hash FROM users ORDER BY created_at")).all()
        names = [row.username for row in rows]
        assert names[:5] == ["maya", "maya-2", "user-42", "x-user", "a-b-tag"]
        assert len(set(names)) == len(emails)
        assert all(normalize_username(name) == name for name in names)
        assert {row.password_hash for row in rows} == {"hash"}
        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()
        assert {column["name"] for column in inspect(connection).get_columns("users")} == {"id", "email", "password_hash", "created_at"}
