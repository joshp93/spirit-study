"""SQLite blackboard with append-only entries and expiring leases."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from spirit_study.contracts.blackboard import (
    BlackboardEntry,
    EntryKind,
    EntryStatus,
)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def _now() -> datetime:
    """Return the current UTC time."""
    return datetime.now(UTC)


def _iso(value: datetime | None) -> str | None:
    """Serialise a datetime for storage."""
    return value.isoformat() if value is not None else None


def _parse(value: str | None) -> datetime | None:
    """Parse a stored datetime."""
    return datetime.fromisoformat(value) if value else None


class Blackboard:
    """A per-run blackboard backed by a SQLite file."""

    def __init__(self, path: Path | str, run_id: str = ""):
        self.path = Path(path)
        self._run = run_id
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            self.path, check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA busy_timeout=5000")
        self._connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        self._connection.commit()

    def close(self) -> None:
        """Close the underlying connection."""
        with self._lock:
            self._connection.close()

    def __enter__(self) -> Blackboard:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _row(self, row: sqlite3.Row) -> BlackboardEntry:
        """Convert a database row into an entry."""
        return BlackboardEntry(
            entry_id=row["entry_id"],
            run_id=row["run_id"],
            kind=row["kind"],
            status=row["status"],
            owner=row["owner"],
            lease_expires_at=_parse(row["lease_expires_at"]),
            parent_id=row["parent_id"],
            author_agent=row["author_agent"],
            model_profile=row["model_profile"],
            payload=json.loads(row["payload_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def add(
        self,
        entry_id: str,
        kind: EntryKind,
        author_agent: str,
        payload: dict[str, Any],
        *,
        parent_id: str | None = None,
        model_profile: str | None = None,
    ) -> BlackboardEntry:
        """Append one entry, returning the existing entry when the ID already exists.

        The operation is idempotent so a retried activity can safely repeat a
        successful write whose acknowledgement was lost.

        Raises:
            ValueError: The same entry ID already exists with a different payload.
        """
        timestamp = _now()
        with self._lock:
            existing = self.get(entry_id)
            if existing is not None:
                if existing.payload != payload:
                    raise ValueError(
                        f"entry {entry_id!r} already exists with a different payload"
                    )
                return existing
            self._connection.execute(
                """
                INSERT OR IGNORE INTO entry
                    (entry_id, run_id, kind, status, owner, lease_expires_at,
                     parent_id, author_agent, model_profile, payload_json,
                     created_at, updated_at)
                VALUES (?, ?, ?, 'open', NULL, NULL, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry_id,
                    self._run,
                    kind,
                    parent_id,
                    author_agent,
                    model_profile,
                    json.dumps(payload, sort_keys=True, default=str),
                    _iso(timestamp),
                    _iso(timestamp),
                ),
            )
            self._connection.commit()
            entry = self.get(entry_id)
        if entry is None:
            raise RuntimeError(f"entry {entry_id} was not persisted")
        if entry.payload != payload:
            raise ValueError(
                f"entry {entry_id!r} already exists with a different payload"
            )
        return entry


    def set_run_id(self, run_id: str) -> None:
        """Record the run id used for entries added after this call."""
        self._run = run_id

    @property
    def run_id(self) -> str:
        """Return the run id for this blackboard."""
        return self._run

    def get(self, entry_id: str) -> BlackboardEntry | None:
        """Return one entry by ID."""
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM entry WHERE entry_id = ?", (entry_id,)
            ).fetchone()
        return self._row(row) if row else None

    def entries(
        self,
        *,
        kind: EntryKind | None = None,
        status: EntryStatus | None = None,
        parent_id: str | None = None,
    ) -> list[BlackboardEntry]:
        """Return matching entries in stable creation order."""
        clauses: list[str] = []
        values: list[Any] = []
        if kind is not None:
            clauses.append("kind = ?")
            values.append(kind)
        if status is not None:
            clauses.append("status = ?")
            values.append(status)
        if parent_id is not None:
            clauses.append("parent_id = ?")
            values.append(parent_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._connection.execute(
                f"SELECT * FROM entry {where} ORDER BY created_at, entry_id",
                values,
            ).fetchall()
        return [self._row(row) for row in rows]

    def claim(self, entry_id: str, owner: str, ttl_seconds: int) -> bool:
        """Lease an open entry to one owner, or reclaim an expired lease."""
        now = _now()
        expires = now + timedelta(seconds=ttl_seconds)
        with self._lock:
            row = self._connection.execute(
                "SELECT status, lease_expires_at FROM entry WHERE entry_id = ?",
                (entry_id,),
            ).fetchone()
            if row is None:
                return False
            if row["status"] not in {"open", "investigating"}:
                return False
            if row["status"] == "investigating":
                expiry = _parse(row["lease_expires_at"])
                if expiry is not None and expiry > now:
                    return False
            self._connection.execute(
                """
                UPDATE entry
                SET status = 'investigating', owner = ?, lease_expires_at = ?,
                    updated_at = ?
                WHERE entry_id = ?
                """,
                (owner, _iso(expires), _iso(now), entry_id),
            )
            self._connection.commit()
        return True

    def release(self, entry_id: str) -> BlackboardEntry:
        """Return a claimed entry to ``open``."""
        return self._transition(entry_id, "open")

    def resolve(self, entry_id: str, payload: dict[str, Any]) -> BlackboardEntry:
        """Mark an entry resolved and merge its payload."""
        return self._transition(entry_id, "resolved", payload)

    def abandon(self, entry_id: str, reason: str) -> BlackboardEntry:
        """Mark an entry abandoned and record why."""
        return self._transition(entry_id, "abandoned", {"reason": reason})

    def _transition(
        self,
        entry_id: str,
        status: EntryStatus,
        payload: dict[str, Any] | None = None,
    ) -> BlackboardEntry:
        """Update status, owner and payload in one transaction."""
        now = _now()
        with self._lock:
            current = self.get(entry_id)
            if current is None:
                raise KeyError(entry_id)
            merged = dict(current.payload)
            if payload:
                merged.update(payload)
            self._connection.execute(
                """
                UPDATE entry
                SET status = ?, owner = NULL, lease_expires_at = NULL,
                    payload_json = ?, updated_at = ?
                WHERE entry_id = ?
                """,
                (
                    status,
                    json.dumps(merged, sort_keys=True, default=str),
                    _iso(now),
                    entry_id,
                ),
            )
            self._connection.commit()
        entry = self.get(entry_id)
        if entry is None:
            raise RuntimeError(f"entry {entry_id} disappeared")
        return entry

    def expire_leases(self) -> int:
        """Return expired leases to ``open`` and report how many changed."""
        now = _now()
        with self._lock:
            cursor = self._connection.execute(
                """
                UPDATE entry
                SET status = 'open', owner = NULL, lease_expires_at = NULL,
                    updated_at = ?
                WHERE status = 'investigating'
                  AND lease_expires_at IS NOT NULL
                  AND lease_expires_at < ?
                """,
                (_iso(now), _iso(now)),
            )
            self._connection.commit()
        return int(cursor.rowcount or 0)

    def reset(self) -> None:
        """Delete every entry. Used only when a run is explicitly forced."""
        with self._lock:
            self._connection.execute("DELETE FROM entry")
            self._connection.commit()

    def count(self, *, kind: EntryKind | None = None) -> int:
        """Return the number of entries, optionally filtered by kind."""
        if kind is None:
            row = self._connection.execute("SELECT COUNT(*) FROM entry").fetchone()
        else:
            row = self._connection.execute(
                "SELECT COUNT(*) FROM entry WHERE kind = ?", (kind,)
            ).fetchone()
        return int(row[0])
