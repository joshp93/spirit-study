"""Reconstruct per-edition readings from TAGNT membership and displacement flags."""

from __future__ import annotations

import re
import sqlite3

DISPLACEMENT = re.compile(r"^([»«])(\d+)$")
EDITION_LIST = re.compile(r"[A-Za-z0-9]+")

MEMBER = tuple[object, int, str | None]


def displacement_delta(value: str | None) -> int:
    """Return the signed word-order displacement for a TAGNT flag."""
    if not value:
        return 0
    match = DISPLACEMENT.match(value)
    if match is None:
        return 0
    magnitude = int(match.group(2))
    return magnitude if match.group(1) == "»" else -magnitude


def _edition_names(value: str | None) -> list[str]:
    """Split a variant reading's edition list into names."""
    if not value:
        return []
    return EDITION_LIST.findall(value)


def _sort_key(word: int, displacement: str | None) -> tuple[int, int]:
    """Return the edition order key for one word."""
    return (word + displacement_delta(displacement), word)


def _members_for_verse(
    connection: sqlite3.Connection,
    book: str,
    chapter: int,
    verse: int,
) -> tuple[
    dict[str, list[tuple[object, int, str | None]]],
    dict[int, dict[str, str | None]],
    dict[str, tuple[int, list[str]]],
]:
    """Return edition members, per-token memberships and variant-only readings."""
    membership = connection.execute(
        """
        SELECT t.id, t.occ_key, t.word, em.edition, em.displacement
        FROM token t JOIN edition_membership em ON em.token_id = t.id
        WHERE t.corpus = 'greek_nt' AND t.book = ? AND t.chapter = ? AND t.verse = ?
        ORDER BY t.word, t.id
        """,
        (book, chapter, verse),
    ).fetchall()
    editions: dict[str, list[tuple[object, int, str | None]]] = {}
    per_token: dict[int, dict[str, str | None]] = {}
    for item in membership:
        editions.setdefault(item["edition"], []).append(
            (item["id"], item["word"], item["displacement"])
        )
        per_token.setdefault(item["id"], {})[item["edition"]] = item["displacement"]

    variants = connection.execute(
        """
        SELECT word, editions FROM variant_reading
        WHERE corpus = 'greek_nt' AND book = ? AND chapter = ? AND verse = ?
        """,
        (book, chapter, verse),
    ).fetchall()
    variant_rows: dict[str, tuple[int, list[str]]] = {}
    for variant in variants:
        names = _edition_names(variant["editions"])
        reading_key = f"{book}.{chapter}.{verse}#{variant['word']:02d}"
        variant_rows[reading_key] = (variant["word"], names)
        for name in names:
            editions.setdefault(name, []).append((f"variant:{reading_key}", variant["word"], None))
    return editions, per_token, variant_rows


def build_edition_readings(connection: sqlite3.Connection) -> dict[str, int]:
    """Build ``edition_reading`` rows for every Greek focus occurrence."""
    connection.execute("DELETE FROM edition_reading")
    focus_rows = connection.execute(
        """
        SELECT occ_key, book, chapter, verse, word, id
        FROM token
        WHERE corpus = 'greek_nt' AND strong_base = 'G4151'
        ORDER BY book, chapter, verse, word, id
        """
    ).fetchall()

    verses: dict[tuple[str, int, int], list[sqlite3.Row]] = {}
    for row in focus_rows:
        verses.setdefault((row["book"], row["chapter"], row["verse"]), []).append(row)

    inserted = 0
    for (book, chapter, verse), focus in verses.items():
        editions, per_token, variant_rows = _members_for_verse(
            connection, book, chapter, verse
        )
        for edition, members in editions.items():
            ordered = sorted(members, key=lambda item: (*_sort_key(item[1], item[2]), str(item[0])))
            positions = {member[0]: index + 1 for index, member in enumerate(ordered)}

            for item in focus:
                reading_key = f"base:{item['occ_key']}"
                displacement = per_token.get(item["id"], {}).get(edition)
                present = 1 if item["id"] in per_token and edition in per_token[item["id"]] else 0
                connection.execute(
                    """
                    INSERT OR REPLACE INTO edition_reading
                        (edition, reading_key, occ_key, source, book, chapter, verse,
                         word, strong_base, present, position, displacement)
                    VALUES (?, ?, ?, 'tagnt', ?, ?, ?, ?, 'G4151', ?, ?, ?)
                    """,
                    (
                        edition,
                        reading_key,
                        item["occ_key"],
                        book,
                        chapter,
                        verse,
                        item["word"],
                        present,
                        positions.get(item["id"]) if present else None,
                        displacement if present else None,
                    ),
                )
                inserted += 1

            for reading_key, (word, names) in variant_rows.items():
                present = 1 if edition in names else 0
                key = f"variant:{reading_key}"
                connection.execute(
                    """
                    INSERT OR REPLACE INTO edition_reading
                        (edition, reading_key, occ_key, source, book, chapter, verse,
                         word, strong_base, present, position, displacement)
                    VALUES (?, ?, NULL, 'variant', ?, ?, ?, ?, 'G4151', ?, ?, NULL)
                    """,
                    (
                        edition,
                        key,
                        book,
                        chapter,
                        verse,
                        word,
                        present,
                        positions.get(key) if present else None,
                    ),
                )
                inserted += 1

    connection.commit()
    return {"rows": inserted, "verses": len(verses)}


def edition_summary(connection: sqlite3.Connection) -> list[dict[str, object]]:
    """Return presence counts per edition for the focus lexeme."""
    rows = connection.execute(
        """
        SELECT edition,
               SUM(CASE WHEN source = 'tagnt' AND present = 1 THEN 1 ELSE 0 END) AS present,
               SUM(CASE WHEN source = 'variant' AND present = 1 THEN 1 ELSE 0 END) AS variant_only,
               COUNT(*) AS rows
        FROM edition_reading
        GROUP BY edition
        ORDER BY edition
        """
    ).fetchall()
    return [dict(row) for row in rows]
