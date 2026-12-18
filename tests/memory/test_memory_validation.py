from types import SimpleNamespace

import pytest
from sqlalchemy import JSON, Column, DateTime, MetaData, String, Table, create_engine
from sqlalchemy.orm import Session

from app.auth.database import Base
from app.memory.models import EngineeringMemory
from app.memory.validation import (
    MemoryValidationError,
    canonical_hash,
    normalize_content,
    validate_and_stage_candidate,
)
from app.projects.models import Project


def setup_db():
    engine = create_engine("sqlite:///:memory:")
    # Register the conversation table used by provenance checks.
    if "conversations" not in Base.metadata.tables:
        Table(
            "conversations", Base.metadata,
            Column("id", String(36), primary_key=True),
            Column("user_id", String(36), nullable=False),
            Column("session_id", String(100), nullable=False),
            Column("title", String(120), nullable=False),
            Column("created_at", DateTime(timezone=True)),
            Column("updated_at", DateTime(timezone=True)),
        )
    if "users" not in Base.metadata.tables:
        Table("users", Base.metadata, Column("id", String(36), primary_key=True))
    Base.metadata.create_all(engine)
    db = Session(engine)
    db.execute(
        Base.metadata.tables["users"]
        .insert()
        .values(
            id="u1",
            email="u1@example.test",
            password_hash="test-only-placeholder-hash",
        )
    )
    db.execute(Base.metadata.tables["conversations"].insert().values(
        id="c1", user_id="u1", session_id="s1", title="Test"
    ))
    db.add(Project(id="p1", user_id="u1", name="Project", workspace_key="wk1", status="active"))
    db.commit()
    return db


def candidate(**overrides):
    values = dict(
        user_id="u1", project_id="p1", scope_key="p1", memory_type="convention",
        content="Use explicit SQLAlchemy sessions for database operations in services.",
        confidence=0.9,
        evidence={"source": "conversation", "conversation_id": "c1", "message_ids": ["m1"]},
        source_conversation_id="c1", status="candidate",
    )
    values.update(overrides)
    return SimpleNamespace(**values)


def test_normalizes_whitespace_and_hash_is_stable():
    text = normalize_content("  Use explicit SQLAlchemy sessions\n for database operations in services.  ")
    assert text == "Use explicit SQLAlchemy sessions for database operations in services."
    assert canonical_hash(text) == canonical_hash("Use explicit SQLAlchemy sessions for database operations in services.")


def test_rejects_empty_short_long_and_secret_content():
    for text in ("", "too short", "x" * 1201, "api_key=supersecretvalue123 is configured in this project","The database password is TEST_SECRET_12345.",):
        with pytest.raises(MemoryValidationError):
            normalize_content(text)


def test_inserts_candidate_only():
    db = setup_db()
    result = validate_and_stage_candidate(db, candidate())
    db.commit()
    stored = db.get(EngineeringMemory, result.memory_id)
    assert result.disposition == "inserted"
    assert stored.status == "candidate"
    assert stored.dedupe_hash == canonical_hash(stored.content)
    db.close()


def test_rejects_project_not_owned_by_user():
    db = setup_db()
    with pytest.raises(MemoryValidationError, match="not owned"):
        validate_and_stage_candidate(db, candidate(user_id="other"))
    db.close()


def test_rejects_archived_project():
    db = setup_db()
    project = db.get(Project, "p1")
    project.status = "archived"
    db.commit()
    with pytest.raises(MemoryValidationError, match="not active"):
        validate_and_stage_candidate(db, candidate())
    db.close()


def test_rejects_unowned_source_conversation():
    db = setup_db()
    with pytest.raises(MemoryValidationError, match="not owned"):
        validate_and_stage_candidate(db, candidate(source_conversation_id="other-conv"))
    db.close()


def test_rejects_project_memory_without_conversation_provenance():
    db = setup_db()
    with pytest.raises(MemoryValidationError, match="require an owned source conversation"):
        validate_and_stage_candidate(db, candidate(source_conversation_id=None))
    db.close()


def test_exact_duplicate_is_not_inserted():
    db = setup_db()
    first = validate_and_stage_candidate(db, candidate())
    db.commit()
    second = validate_and_stage_candidate(db, candidate())
    assert first.memory_id
    assert second.disposition == "exact_duplicate"
    assert second.duplicate_of == first.memory_id
    db.close()


def test_near_duplicate_is_not_inserted():
    db = setup_db()
    first = validate_and_stage_candidate(db, candidate())
    db.commit()
    second = validate_and_stage_candidate(db, candidate(
        content="Use explicit SQLAlchemy sessions for database operations inside services."
    ))
    assert first.memory_id
    assert second.disposition == "near_duplicate"
    db.close()


def test_possible_contradiction_is_staged_for_review_not_activated():
    db = setup_db()
    original = validate_and_stage_candidate(db, candidate(
        content="Use explicit SQLAlchemy sessions for database operations in services."
    ))
    db.commit()
    record = db.get(EngineeringMemory, original.memory_id)
    record.status = "active"
    db.commit()

    result = validate_and_stage_candidate(db, candidate(
        content="Do not use explicit SQLAlchemy sessions for database operations in services."
    ))
    db.commit()
    staged = db.get(EngineeringMemory, result.memory_id)
    assert result.disposition == "conflict_candidate"
    assert original.memory_id in result.conflicts_with
    assert staged.status == "candidate"
    assert staged.evidence["validation"]["review_required"] is True
    assert record.status == "active"
    db.close()


def test_rejects_invalid_confidence_and_evidence_shape():
    db = setup_db()
    with pytest.raises(MemoryValidationError, match="Confidence"):
        validate_and_stage_candidate(db, candidate(confidence=True))
    with pytest.raises(MemoryValidationError, match="Evidence"):
        validate_and_stage_candidate(db, candidate(evidence=[]))
    db.close()


def test_rejects_mismatched_scope_key():
    db = setup_db()
    with pytest.raises(MemoryValidationError, match="scope_key"):
        validate_and_stage_candidate(db, candidate(scope_key="user"))
    db.close()


def test_near_duplicate_threshold_must_be_valid():
    db = setup_db()
    with pytest.raises(ValueError):
        validate_and_stage_candidate(db, candidate(), near_duplicate_threshold=0)
    db.close()
