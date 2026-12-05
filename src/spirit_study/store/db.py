"""SQLite connection and schema management."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from spirit_study.config.paths import database_path

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    """Open the corpus database, creating its parent directory if needed."""
    target = Path(path) if path is not None else database_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(target)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def reset(connection: sqlite3.Connection) -> None:
    """Drop and recreate every corpus table."""
    connection.executescript(
        """
        DROP TABLE IF EXISTS edition_membership;
        DROP TABLE IF EXISTS variant_reading;
        DROP TABLE IF EXISTS token;
        """
    )
    connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    connection.commit()
