"""Engine / session management and provider seeding."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from ..config import get_settings
from ..models import Base, Provider as ProviderORM, ProviderKind
from ..providers import Provider, load_providers, list_providers

_engine: Engine | None = None
_SessionLocal: sessionmaker | None = None


def create_engine_from_settings(url: str | None = None) -> Engine:
    """Create the SQLAlchemy engine from env (or an explicit URL)."""
    global _engine, _SessionLocal
    settings = get_settings()
    database_url = url or settings.database_url

    # Ensure the SQLite parent directory exists.
    if database_url.startswith("sqlite:///"):
        path = database_url.replace("sqlite:///", "", 1)
        if path and path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)

    connect_args = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    _engine = create_engine(database_url, future=True, connect_args=connect_args)
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False, class_=Session)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        return create_engine_from_settings()
    return _engine


def init_db(url: str | None = None) -> None:
    """Create all tables (idempotent)."""
    engine = create_engine_from_settings(url) if url else get_engine()
    Base.metadata.create_all(engine)


@contextmanager
def get_session() -> Iterator[Session]:
    """Context manager yielding a session (committed on success)."""
    if _SessionLocal is None:
        get_engine()
    assert _SessionLocal is not None
    session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def upsert_provider(session: Session, p: Provider) -> ProviderORM:
    """Insert or update a Provider row from a registry entry."""
    existing = session.scalars(select(ProviderORM).where(ProviderORM.slug == p.slug)).first()
    if existing is None:
        existing = ProviderORM(
            name=p.name,
            slug=p.slug,
            kind=ProviderKind(p.kind.value),
            official_pricing_url=p.official_pricing_url,
            listed_on=list(p.listed_on),
        )
        session.add(existing)
    else:
        existing.name = p.name
        existing.kind = ProviderKind(p.kind.value)
        existing.official_pricing_url = p.official_pricing_url
        existing.listed_on = list(p.listed_on)
    session.flush()
    return existing


def seed_providers(session: Session) -> int:
    """Seed all providers from the bundled CSV. Returns number upserted."""
    providers = load_providers()
    count = 0
    for p in providers:
        upsert_provider(session, p)
        count += 1
    session.flush()
    return count
