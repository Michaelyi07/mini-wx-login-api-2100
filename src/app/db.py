"""SQLAlchemy 2.0 engine/session factory (sync)."""
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

_engine = None
_session_factory = None


def get_engine(database_url: str):
    global _engine
    if _engine is None:
        _engine = create_engine(database_url, pool_pre_ping=True)
    return _engine


def get_session_factory(database_url: str):
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(database_url), expire_on_commit=False)
    return _session_factory


def new_session(database_url: str) -> Session:
    return get_session_factory(database_url)()
