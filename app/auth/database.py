from functools import lru_cache
from collections.abc import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from app.auth.config import get_database_url

class Base(DeclarativeBase):
    pass

@lru_cache(maxsize=1)
def engine():
    return create_engine(get_database_url(), pool_pre_ping=True, pool_recycle=1800)

@lru_cache(maxsize=1)
def session_factory():
    return sessionmaker(bind=engine(), autoflush=False, autocommit=False, expire_on_commit=False)

def get_db() -> Generator[Session, None, None]:
    db = session_factory()()
    try:
        yield db
    finally:
        db.close()
