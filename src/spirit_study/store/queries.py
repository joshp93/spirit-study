"""Corpus queries used by the CLI and pipeline."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence


def token_counts(
    connection: sqlite3.Connection,
    bases: Sequence[str] | None = None,
) -> list[dict[str, object]]:
    """Return token counts grouped by corpus and Strong's base, optionally filtered."""
    if bases:
        placeholders = ", ".join("?" for _ in bases)
        rows = connection.execute(
            f"""
            SELECT corpus, strong_base, COUNT(*) AS occurrences
            FROM token
            WHERE strong_base IN ({placeholders})
            GROUP BY corpus, strong_base
            ORDER BY corpus, strong_base
            """,
            tuple(bases),
        ).fetchall()
    else:
        rows = connection.execute(
            """
            SELECT corpus, strong_base, COUNT(*) AS occurrences
            FROM token
            GROUP BY corpus, strong_base
            ORDER BY corpus, strong_base
            """
        ).fetchall()
    return [dict(row) for row in rows]


def edition_counts(
    connection: sqlite3.Connection,
    bases: Sequence[str] = ("G4151",),
) -> list[dict[str, object]]:
    """Return edition membership counts for the focus lexeme, most common first."""
    placeholders = ", ".join("?" for _ in bases)
    rows = connection.execute(
        f"""
        SELECT em.edition, COUNT(*) AS occurrences
        FROM edition_membership em JOIN token t ON t.id = em.token_id
        WHERE t.strong_base IN ({placeholders})
        GROUP BY em.edition
        ORDER BY occurrences DESC, em.edition
        """,
        tuple(bases),
    ).fetchall()
    return [dict(row) for row in rows]


def variant_counts(connection: sqlite3.Connection) -> list[dict[str, object]]:
    """Return variant-only reading counts grouped by Strong's base."""
    rows = connection.execute(
        """
        SELECT strong_base, COUNT(*) AS occurrences
        FROM variant_reading
        GROUP BY strong_base
        ORDER BY strong_base
        """
    ).fetchall()
    return [dict(row) for row in rows]
