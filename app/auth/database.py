from functools import lru_cache
from collections.abc import Generator
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.auth.config import get_database_url


class Base(DeclarativeBase):
    pass


def _positive_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer.") from exc
    if value < 1:
        raise RuntimeError(f"{name} must be greater than zero.")
    return value


@lru_cache(maxsize=1)
def engine():
    # Size this per process: total potential DB connections =
    # (API instances * API_POOL_SIZE) + (worker instances * WORKER_POOL_SIZE).
    pool_size = _positive_int("DB_POOL_SIZE", 5)
    max_overflow = _positive_int("DB_MAX_OVERFLOW", 5)
    pool_timeout = _positive_int("DB_POOL_TIMEOUT", 30)
    pool_recycle = _positive_int("DB_POOL_RECYCLE", 1800)
    database_url = get_database_url()
    if database_url.startswith("sqlite"):
        # SQLite's in-memory/test pool implementations do not accept the
        # PostgreSQL QueuePool sizing arguments.
        return create_engine(database_url, pool_pre_ping=True)
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=pool_recycle,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_use_lifo=True,
    )


@lru_cache(maxsize=1)
def session_factory():
    return sessionmaker(
        bind=engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    db = session_factory()()
    try:
        yield db
    finally:
        db.close()
