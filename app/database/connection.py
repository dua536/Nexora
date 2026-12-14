"""Database engine, session handling and a small migration framework."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .models import Base

log = logging.getLogger(__name__)

Migration = Callable[[Engine], None]


class DatabaseError(Exception):
    """Raised for any database failure, with a readable message."""


def _migration_001(engine: Engine) -> None:
    """Baseline schema (created by ``Base.metadata.create_all``)."""


# Ordered list of (target_version, function). To change the schema later, append
# a new entry with the next version number; it runs once for existing databases.
MIGRATIONS: list[tuple[int, Migration]] = [(1, _migration_001)]


def run_migrations(engine: Engine, migrations: list[tuple[int, Migration]] | None = None) -> int:
    """Apply pending migrations tracked through ``PRAGMA user_version``. Returns the final version."""
    migrations = sorted(migrations if migrations is not None else MIGRATIONS, key=lambda m: m[0])
    with engine.connect() as conn:
        current = conn.execute(text("PRAGMA user_version")).scalar() or 0
    for version, fn in migrations:
        if version > current:
            log.info("Applying database migration %s", version)
            fn(engine)
            with engine.begin() as conn:
                conn.execute(text(f"PRAGMA user_version = {int(version)}"))
            current = version
    return current


class Database:
    """Owns the SQLAlchemy engine and hands out transactional sessions."""

    def __init__(self, path: Path | str | None = None):
        self.path = None if path in (None, ":memory:") else Path(path)
        if self.path is None:
            self.engine = create_engine(
                "sqlite://",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.engine = create_engine(
                f"sqlite:///{self.path.as_posix()}",
                connect_args={"check_same_thread": False, "timeout": 30},
            )
        self._memory = self.path is None

        @event.listens_for(self.engine, "connect")
        def _pragmas(dbapi_conn, _record):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA busy_timeout=30000")
            if not self._memory:
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA synchronous=NORMAL")
            cur.close()

        self._factory = sessionmaker(self.engine, expire_on_commit=False, future=True)
        self._listeners: list[Callable[[str], None]] = []

    # -- lifecycle -----------------------------------------------------
    def initialize(self, migrations: list[tuple[int, Migration]] | None = None) -> int:
        try:
            Base.metadata.create_all(self.engine)
            return run_migrations(self.engine, migrations)
        except SQLAlchemyError as exc:
            raise DatabaseError(f"Could not initialise the database: {exc}") from exc

    def dispose(self) -> None:
        self.engine.dispose()

    def check(self) -> bool:
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError:
            return False

    # -- sessions ------------------------------------------------------
    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        session = self._factory()
        try:
            yield session
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            log.exception("Database error")
            raise DatabaseError(f"Database error: {exc.__class__.__name__}: {exc}") from exc
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # -- change notifications (used by the UI to refresh) ---------------
    def subscribe(self, fn: Callable[[str], None]) -> None:
        self._listeners.append(fn)

    def notify(self, kind: str) -> None:
        for fn in list(self._listeners):
            try:
                fn(kind)
            except Exception:  # listeners must never break a write
                log.exception("Database listener failed")
