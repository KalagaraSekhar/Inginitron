"""Evidence, scope, duplicate and conflict validation for memory candidates.

This module is deliberately conservative. It never activates a memory. Exact
and near duplicates are reported rather than inserted; possible contradictions
are retained as candidates with review metadata for human approval.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.memory.extraction import ALLOWED_MEMORY_TYPES, contains_secret
from app.memory.models import EngineeringMemory
from app.projects.models import Project

MAX_CONTENT_CHARS = 1_200
MIN_CONTENT_CHARS = 24
MAX_EVIDENCE_BYTES = 16_384
MIN_CONFIDENCE = 0.50
DEFAULT_NEAR_DUPLICATE_THRESHOLD = 0.78

_WORD_RE = re.compile(r"[a-z0-9_+#.-]+", re.I)
_NEGATIONS = {"not", "never", "no", "without", "avoid", "disable", "disabled", "cannot", "can't", "dont", "don't"}
_SECRET_KEY_RE = re.compile(r"(?:api[_-]?key|secret|password|passwd|token|private[_-]?key|credential)", re.I)


class MemoryValidationError(ValueError):
    """Candidate failed a required safety, evidence, or scope check."""


@dataclass(frozen=True, slots=True)
class MemoryValidationResult:
    disposition: str  # inserted | conflict_candidate | exact_duplicate | near_duplicate
    memory_id: str | None = None
    duplicate_of: str | None = None
    conflicts_with: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


def normalize_content(content: str) -> str:
    if not isinstance(content, str):
        raise MemoryValidationError("Memory content must be text.")
    normalized = " ".join(content.split())
    if not MIN_CONTENT_CHARS <= len(normalized) <= MAX_CONTENT_CHARS:
        raise MemoryValidationError(
            f"Memory content must contain {MIN_CONTENT_CHARS}–{MAX_CONTENT_CHARS} characters."
        )
    if contains_secret(normalized):
        raise MemoryValidationError("Memory content appears to contain a secret or credential.")
    return normalized


def canonical_hash(content: str) -> str:
    canonical = " ".join(content.casefold().split())
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _validate_evidence(evidence: Any, *, conversation_id: str | None, project_id: str | None) -> dict[str, Any]:
    if not isinstance(evidence, Mapping):
        raise MemoryValidationError("Evidence must be a JSON object.")
    result = dict(evidence)
    try:
        encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise MemoryValidationError("Evidence must contain JSON-serializable values.") from exc
    if len(encoded.encode("utf-8")) > MAX_EVIDENCE_BYTES:
        raise MemoryValidationError("Evidence exceeds the 16 KB limit.")
    if _SECRET_KEY_RE.search(encoded) or contains_secret(encoded):
        raise MemoryValidationError("Evidence appears to contain a secret or credential.")
    source = result.get("source")
    if source not in {"conversation", "tool_result", "repository", "manual"}:
        raise MemoryValidationError("Evidence source must be conversation, tool_result, repository, or manual.")
    if conversation_id and result.get("conversation_id") not in {None, conversation_id}:
        raise MemoryValidationError("Evidence conversation_id does not match candidate provenance.")
    if project_id and not (conversation_id or result.get("support") or result.get("source_ref")):
        raise MemoryValidationError("Project memories require conversation or source evidence.")
    return result


def _tokens(value: str) -> set[str]:
    return {token.casefold() for token in _WORD_RE.findall(value) if len(token) > 1}


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def _polarity(value: str) -> frozenset[str]:
    return frozenset(token for token in _tokens(value) if token in _NEGATIONS)


def _same_scope_query(db: Session, *, user_id: str, project_id: str | None):
    query = select(EngineeringMemory).where(
        EngineeringMemory.user_id == user_id,
        EngineeringMemory.project_id.is_(None) if project_id is None
        else EngineeringMemory.project_id == project_id,
        EngineeringMemory.status.in_(("candidate", "active")),
    )
    return db.scalars(query).all()


def _validate_owner_and_provenance(db: Session, candidate: Any) -> None:
    user_id = getattr(candidate, "user_id", None)
    project_id = getattr(candidate, "project_id", None)
    conversation_id = getattr(candidate, "source_conversation_id", None)
    if not isinstance(user_id, str) or not user_id.strip():
        raise MemoryValidationError("A user_id is required.")

    if project_id is not None:
        project = db.scalar(select(Project).where(
            Project.id == project_id,
            Project.user_id == user_id,
            Project.status == "active",
        ))
        if project is None:
            raise MemoryValidationError("Project does not exist, is not active, or is not owned by this user.")

    if conversation_id:
        conversation_table = EngineeringMemory.metadata.tables.get("conversations")
        if conversation_table is None:
            # Base metadata may not have been populated by app.conversations import yet.
            try:
                from app.conversations import Conversation  # type: ignore
                conversation_table = Conversation.__table__
            except (ImportError, AttributeError) as exc:
                raise MemoryValidationError("Conversation model is unavailable for provenance validation.") from exc
        owner_column = conversation_table.c.get("user_id")
        id_column = conversation_table.c.get("id")
        if owner_column is None or id_column is None:
            raise MemoryValidationError("Conversation table is missing ownership columns.")
        found = db.execute(select(id_column).where(
            id_column == conversation_id, owner_column == user_id
        )).first()
        if found is None:
            raise MemoryValidationError("Source conversation does not exist or is not owned by this user.")
    elif project_id is not None:
        raise MemoryValidationError("Project-specific memories require an owned source conversation.")


def validate_and_stage_candidate(
    db: Session,
    candidate: Any,
    *,
    near_duplicate_threshold: float = DEFAULT_NEAR_DUPLICATE_THRESHOLD,
) -> MemoryValidationResult:
    """Validate, deduplicate and stage one candidate in the current transaction.

    The caller controls commit/rollback. This function only inserts status='candidate'.
    Possible conflicts are inserted as candidates with evidence.review_required=true.
    """
    if not 0.0 < near_duplicate_threshold <= 1.0:
        raise ValueError("near_duplicate_threshold must be in (0, 1].")

    user_id = getattr(candidate, "user_id", None)
    project_id = getattr(candidate, "project_id", None)
    scope_key = project_id if project_id is not None else "user"
    if getattr(candidate, "scope_key", scope_key) != scope_key:
        raise MemoryValidationError("Candidate scope_key does not match its project scope.")
    _validate_owner_and_provenance(db, candidate)

    memory_type = getattr(candidate, "memory_type", None)
    if memory_type not in ALLOWED_MEMORY_TYPES:
        raise MemoryValidationError("Unsupported memory_type.")
    content = normalize_content(getattr(candidate, "content", None))
    confidence = getattr(candidate, "confidence", None)
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise MemoryValidationError("Confidence must be a number.")
    confidence = float(confidence)
    if not MIN_CONFIDENCE <= confidence <= 1.0:
        raise MemoryValidationError("Confidence must be between 0.50 and 1.00.")

    conversation_id = getattr(candidate, "source_conversation_id", None)
    evidence = _validate_evidence(
        getattr(candidate, "evidence", None),
        conversation_id=conversation_id,
        project_id=project_id,
    )
    dedupe_hash = canonical_hash(content)

    existing = _same_scope_query(db, user_id=user_id, project_id=project_id)
    for memory in existing:
        if memory.dedupe_hash == dedupe_hash:
            return MemoryValidationResult(
                disposition="exact_duplicate", duplicate_of=memory.id,
                warnings=("An identical memory already exists in this user/project scope.",),
            )

    new_tokens = _tokens(content)
    conflicts: list[str] = []
    for memory in existing:
        if memory.memory_type != memory_type:
            continue
        old_tokens = _tokens(memory.content)
        similarity = _jaccard(new_tokens, old_tokens)
        # Conservative contradiction signal: strong overlap in the factual terms,
        # but opposite explicit negation polarity. This takes precedence over
        # near-duplicate classification and is only a review flag.
        core_new = new_tokens - _NEGATIONS
        core_old = old_tokens - _NEGATIONS
        core_similarity = _jaccard(core_new, core_old)
        if memory.status == "active" and core_similarity >= 0.75 and _polarity(content) != _polarity(memory.content):
            conflicts.append(memory.id)
            continue
        if similarity >= near_duplicate_threshold:
            return MemoryValidationResult(
                disposition="near_duplicate", duplicate_of=memory.id,
                warnings=(f"Lexical similarity {similarity:.2f} meets the near-duplicate threshold.",),
            )

    staged_evidence = dict(evidence)
    disposition = "inserted"
    if conflicts:
        staged_evidence["validation"] = {
            "review_required": True,
            "reason": "possible_contradiction",
            "conflicts_with": conflicts,
            "detector": "lexical_negation_v1",
        }
        disposition = "conflict_candidate"

    record = EngineeringMemory(
        user_id=user_id,
        project_id=project_id,
        scope_key=scope_key,
        memory_type=memory_type,
        content=content,
        evidence=staged_evidence,
        confidence=confidence,
        status="candidate",
        dedupe_hash=dedupe_hash,
        source_conversation_id=conversation_id,
    )
    try:
        # A savepoint preserves unrelated work in the caller's transaction.
        with db.begin_nested():
            db.add(record)
            db.flush()
    except IntegrityError:
        # The database unique constraint is the final guard for concurrent inserts.
        raced = db.scalar(select(EngineeringMemory).where(
            EngineeringMemory.user_id == user_id,
            EngineeringMemory.scope_key == scope_key,
            EngineeringMemory.dedupe_hash == dedupe_hash,
        ))
        if raced is not None:
            return MemoryValidationResult(disposition="exact_duplicate", duplicate_of=raced.id)
        raise

    return MemoryValidationResult(
        disposition=disposition,
        memory_id=record.id,
        conflicts_with=tuple(conflicts),
        warnings=(("Possible contradiction retained for explicit review; no active memory was changed.",) if conflicts else ()),
    )
