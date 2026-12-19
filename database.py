"""Persistent dataset metadata backed by SQLite locally or a managed SQL database."""

from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL

from auth import require_role, setting


def _database_url() -> str | URL:
    configured = setting("DATABASE_URL")
    if configured:
        if configured.startswith("postgres://"):
            return "postgresql+psycopg://" + configured[len("postgres://") :]
        if configured.startswith("postgresql://"):
            return "postgresql+psycopg://" + configured[len("postgresql://") :]
        return configured
    path = Path(setting("DATABASE_PATH", "data/datasets.sqlite3") or "data/datasets.sqlite3")
    if not path.is_absolute():
        path = Path(__file__).resolve().parent / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return URL.create("sqlite", database=str(path))


@lru_cache(maxsize=1)
def _engine() -> Engine:
    url = _database_url()
    if isinstance(url, str) and url.startswith("sqlite:"):
        from sqlalchemy.engine import make_url

        parsed = make_url(url)
        if parsed.database and parsed.database != ":memory:":
            Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(
        url,
        connect_args={"check_same_thread": False} if str(url).startswith("sqlite") else {},
        pool_pre_ping=True,
    )


def init_db() -> None:
    with _engine().begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS datasets (
                    id VARCHAR(36) PRIMARY KEY,
                    filename TEXT NOT NULL,
                    uploaded_at TEXT NOT NULL,
                    storage_path TEXT NOT NULL
                )
                """
            )
        )


def list_datasets() -> list[dict[str, Any]]:
    require_role("ADMIN", "VIEWER")
    with _engine().connect() as connection:
        rows = connection.execute(
            text(
                "SELECT id, filename, uploaded_at, storage_path "
                "FROM datasets ORDER BY uploaded_at DESC, filename"
            )
        ).mappings()
        return [dict(row) for row in rows]


def get_dataset(dataset_id: str) -> dict[str, Any] | None:
    require_role("ADMIN", "VIEWER")
    with _engine().connect() as connection:
        row = connection.execute(
            text(
                "SELECT id, filename, uploaded_at, storage_path "
                "FROM datasets WHERE id = :id"
            ),
            {"id": dataset_id},
        ).mappings().first()
        return dict(row) if row else None


def add_dataset(dataset_id: str, filename: str, storage_path: str) -> None:
    require_role("ADMIN")
    uploaded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _engine().begin() as connection:
        connection.execute(
            text(
                "INSERT INTO datasets (id, filename, uploaded_at, storage_path) "
                "VALUES (:id, :filename, :uploaded_at, :storage_path)"
            ),
            {
                "id": dataset_id,
                "filename": filename,
                "uploaded_at": uploaded_at,
                "storage_path": storage_path,
            },
        )


def remove_dataset(dataset_id: str) -> None:
    require_role("ADMIN")
    with _engine().begin() as connection:
        connection.execute(text("DELETE FROM datasets WHERE id = :id"), {"id": dataset_id})
