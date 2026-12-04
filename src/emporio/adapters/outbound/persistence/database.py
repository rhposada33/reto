"""Explicit SQLAlchemy engine and session lifecycle configuration."""

import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from emporio.adapters.outbound.persistence.models import Base


def normalize_search_text(value: str) -> str:
    """Case-fold text, repair common UTF-8 mojibake where possible, and remove accents."""
    try:
        value = value.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character))


@dataclass(frozen=True, slots=True)
class DatabaseResources:
    """Engine, session factory, and explicit resource management."""

    engine: Engine
    session_factory: sessionmaker[Session]

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Yield a fresh session and always close it after use."""
        with self.session_factory() as session:
            yield session

    def initialize_schema(self) -> None:
        """Create missing tables explicitly; this is not a schema migration tool."""
        Base.metadata.create_all(self.engine)

    def dispose(self) -> None:
        """Close pooled connections."""
        self.engine.dispose()


def create_database_resources(
    database_url: str, *, busy_timeout_seconds: float = 5.0
) -> DatabaseResources:
    """Build an engine without opening a connection during module import."""
    connect_args: dict[str, object] = {}
    if database_url.startswith("sqlite"):
        connect_args["timeout"] = busy_timeout_seconds
        if database_url.startswith("sqlite:///") and ":memory:" not in database_url:
            raw_path = database_url.removeprefix("sqlite:///").partition("?")[0]
            Path(raw_path).expanduser().parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(database_url, connect_args=connect_args)
    if database_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def configure_sqlite(dbapi_connection, connection_record) -> None:
            del connection_record
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute(f"PRAGMA busy_timeout={int(busy_timeout_seconds * 1000)}")
            dbapi_connection.create_function(
                "unicode_fold", 1, normalize_search_text, deterministic=True
            )
            cursor.close()

    return DatabaseResources(engine, sessionmaker(bind=engine, expire_on_commit=False))


def foreign_key_violations(engine: Engine) -> list[tuple[object, ...]]:
    """Return SQLite foreign-key-check rows; other databases are not applicable here."""
    if engine.dialect.name != "sqlite":
        return []
    with engine.connect() as connection:
        return list(connection.exec_driver_sql("PRAGMA foreign_key_check").all())


def integrity_check(engine: Engine) -> list[str]:
    """Return SQLite integrity-check results."""
    if engine.dialect.name != "sqlite":
        return []
    with engine.connect() as connection:
        return [str(row[0]) for row in connection.exec_driver_sql("PRAGMA integrity_check").all()]
