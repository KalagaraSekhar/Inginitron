from sqlalchemy import CheckConstraint, UniqueConstraint

from app.auth.database import Base
from app.auth import models as auth_models  # noqa: F401
from app.projects import models as project_models  # noqa: F401
from app import conversations as conversation_models  # noqa: F401
from app.memory.models import EngineeringMemory


def test_engineering_memory_table_is_registered():
    assert "engineering_memories" in Base.metadata.tables


def test_memory_has_user_project_and_provenance_columns():
    columns = EngineeringMemory.__table__.columns
    assert {"user_id", "project_id", "scope_key", "source_conversation_id"} <= set(columns.keys())


def test_new_memory_defaults_to_candidate_and_medium_confidence():
    assert EngineeringMemory.status.default.arg == "candidate"
    assert EngineeringMemory.confidence.default.arg == 0.5


def test_memory_constraints_cover_lifecycle_confidence_and_deduplication():
    constraints = EngineeringMemory.__table__.constraints
    check_sql = " ".join(
        str(c.sqltext) for c in constraints if isinstance(c, CheckConstraint)
    )
    unique_constraints = [
        c for c in constraints if isinstance(c, UniqueConstraint)
    ]
    assert "candidate" in check_sql and "active" in check_sql
    assert "confidence" in check_sql
    assert any(
        tuple(col.name for col in c.columns) == ("user_id", "scope_key", "dedupe_hash")
        for c in unique_constraints
    )
