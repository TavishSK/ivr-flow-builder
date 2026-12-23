from __future__ import annotations

import os
from collections.abc import Iterator
from importlib import import_module
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def build_engine(database_url: str | None = None) -> Engine:
    url = database_url or os.getenv(
        "DATABASE_URL",
        "sqlite:///./data/ivr_flow_builder.db",
    )

    if url.startswith("sqlite:///") and ":memory:" not in url:
        database_path = Path(
            url.removeprefix("sqlite:///")
        ).expanduser()
        database_path.parent.mkdir(parents=True, exist_ok=True)

    options = {"pool_pre_ping": True}

    if url.startswith("sqlite:"):
        options["connect_args"] = {
            "check_same_thread": False,
        }

        if ":memory:" in url or url == "sqlite://":
            options["poolclass"] = StaticPool

    database_engine = create_engine(url, **options)

    if url.startswith("sqlite:"):

        @event.listens_for(database_engine, "connect")
        def enable_foreign_keys(connection, connection_record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return database_engine


engine = build_engine()

SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    expire_on_commit=False,
    autoflush=False,
)


def create_tables(database_engine: Engine = engine) -> None:
    import_module("app.models.db_models")
    Base.metadata.create_all(bind=database_engine)


def get_db() -> Iterator[Session]:
    database = SessionLocal()
    try:
        yield database
    finally:
        database.close()
