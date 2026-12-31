"""Database access with tenant isolation built into the session.

A request handler never filters by tenant itself. `tenant_session` binds the tenant to the
session, and the listeners below add the filter to every SELECT, UPDATE and DELETE on a
tenant-scoped table and stamp or reject every write.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, ForeignKey, String, create_engine, event
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    ORMExecuteState,
    Session,
    mapped_column,
    sessionmaker,
    with_loader_criteria,
)

from app.config import get_settings


class Base(DeclarativeBase):
    pass


class TenantScoped:
    tenant_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )


class TenantIsolationError(RuntimeError):
    pass


@lru_cache
def get_engine() -> Engine:
    url = get_settings().database_url
    if not url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=10)

    engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(engine, "connect")
    def _pragmas(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


@lru_cache
def _factory() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


@event.listens_for(Session, "do_orm_execute")
def _filter_by_tenant(state: ORMExecuteState) -> None:
    if state.session.info.get("system") or state.is_column_load or state.is_relationship_load:
        return
    if not (state.is_select or state.is_update or state.is_delete):
        return
    tenant_id = state.session.info.get("tenant_id")
    if tenant_id is None:
        raise TenantIsolationError("Session has no tenant; use tenant_session or system_session")
    state.statement = state.statement.options(
        with_loader_criteria(
            TenantScoped, lambda cls: cls.tenant_id == tenant_id, include_aliases=True
        )
    )


@event.listens_for(Session, "before_flush")
def _stamp_tenant(session: Session, _context, _instances) -> None:
    if session.info.get("system"):
        return
    tenant_id = session.info.get("tenant_id")
    for row in [*session.new, *session.dirty, *session.deleted]:
        if not isinstance(row, TenantScoped):
            continue
        if row.tenant_id is None:
            row.tenant_id = tenant_id
        elif row.tenant_id != tenant_id:
            raise TenantIsolationError(f"Refusing to write {type(row).__name__} of another tenant")


@contextmanager
def tenant_session(tenant_id: str) -> Iterator[Session]:
    with _factory()() as session:
        session.info["tenant_id"] = tenant_id
        yield session


@contextmanager
def system_session() -> Iterator[Session]:
    """Unscoped access, for sign-in, seeding and the worker's first lookup only."""
    with _factory()() as session:
        session.info["system"] = True
        yield session
