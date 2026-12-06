"""Map focus occurrences to clauses and build clause-unit passages."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from spirit_study.context.align import align_verse
from spirit_study.context.units import (
    Unit,
    UnitWindowConfig,
    expand_units,
    load_units,
)

FOCUS_SQL = """
SELECT occ_key, corpus, book, chapter, verse, ref_org, word, surface, normalized
FROM token
WHERE (corpus = 'hebrew_ot' AND strong_base IN ('H7307', 'H7308'))
   OR (corpus = 'greek_nt' AND strong_base = 'G4151')
ORDER BY corpus, ref_org, word, id
"""


def org_parts(reference: str) -> tuple[str, int, int]:
    """Split a ``Book.Chapter.Verse`` reference into its parts."""
    book, chapter, verse = reference.rsplit(".", 2)
    return book, int(chapter), int(verse)


@dataclass(frozen=True)
class WindowConfig:
    """Token bounds for a context window."""

    min_tokens: int = 120
    max_tokens: int = 600
    fallback_verses: int = 3


def _insert_mapping(
    connection: sqlite3.Connection,
    occ_key: str,
    clause_id: str | None,
    sentence_id: str | None,
    macula_rowid: int | None,
    confidence: float,
    method: str,
) -> None:
    """Persist one occurrence-to-clause mapping."""
    connection.execute(
        """
        INSERT OR REPLACE INTO token_clause
            (occ_key, clause_id, sentence_id, macula_rowid, confidence, method)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (occ_key, clause_id, sentence_id, macula_rowid, confidence, method),
    )


def map_focus_occurrences(connection: sqlite3.Connection) -> dict[str, int]:
    """Align every focus occurrence to its Macula clause and sentence."""
    connection.execute("DELETE FROM token_clause")
    rows = connection.execute(FOCUS_SQL).fetchall()
    grouped: dict[tuple[str, str, int, int], list[sqlite3.Row]] = {}
    for row in rows:
        book, chapter, verse = org_parts(row["ref_org"])
        key = (row["corpus"], book, chapter, verse)
        grouped.setdefault(key, []).append(row)

    stats = {"macula": 0, "nearest": 0, "sentence_only": 0, "unmapped": 0}
    for (corpus, book, chapter, verse), focus_rows in grouped.items():
        step = connection.execute(
            """
            SELECT occ_key, word, normalized FROM token
            WHERE corpus = ? AND ref_org = ?
            ORDER BY word, id
            """,
            (corpus, f"{book}.{chapter}.{verse}"),
        ).fetchall()
        macula = connection.execute(
            """
            SELECT rowid, xml_id, word, normalized, clause_id, sentence_id
            FROM macula_token
            WHERE corpus = ? AND book = ? AND chapter = ? AND verse = ?
            ORDER BY rowid
            """,
            (corpus, book, chapter, verse),
        ).fetchall()

        alignment = align_verse(
            [item["normalized"] for item in step],
            [item["normalized"] for item in macula],
        )
        index_by_word: dict[int, int] = {}
        for index, item in enumerate(step):
            index_by_word.setdefault(item["word"], index)

        for focus in focus_rows:
            position = index_by_word.get(focus["word"])
            clause_id = sentence_id = None
            macula_rowid = None
            confidence = alignment.confidence
            method = "unmapped"
            if position is not None and position in alignment.mapping:
                matched = macula[alignment.mapping[position]]
                clause_id = matched["clause_id"]
                sentence_id = matched["sentence_id"]
                macula_rowid = matched["rowid"]
                method = "macula"
            elif alignment.mapping:
                anchor = position if position is not None else 0
                nearest = min(alignment.mapping, key=lambda index: abs(index - anchor))
                matched = macula[alignment.mapping[nearest]]
                clause_id = matched["clause_id"]
                sentence_id = matched["sentence_id"]
                macula_rowid = matched["rowid"]
                confidence *= 0.5
                method = "nearest"
            elif macula:
                sentence_id = macula[0]["sentence_id"]
                macula_rowid = macula[0]["rowid"]
                confidence = 0.0
                method = "sentence_only"
            _insert_mapping(
                connection,
                focus["occ_key"],
                clause_id,
                sentence_id,
                macula_rowid,
                confidence,
                method,
            )
            stats[method] = stats.get(method, 0) + 1
    connection.commit()
    return stats


def _render_units(
    connection: sqlite3.Connection,
    corpus: str,
    book: str,
    units: list[Unit],
) -> dict[str, object]:
    """Render a passage from a contiguous run of clause units."""
    first = min(item.first_rowid for item in units)
    last = max(item.last_rowid for item in units)
    tokens = connection.execute(
        """
        SELECT ref, surface FROM macula_token
        WHERE rowid BETWEEN ? AND ?
        ORDER BY rowid
        """,
        (first, last),
    ).fetchall()
    clause_ids = [item.clause_id for item in units if item.clause_id]
    return {
        "id": f"{corpus}:{book}:u{first}-{last}",
        "corpus": corpus,
        "book": book,
        "start_ref": tokens[0]["ref"] if tokens else units[0].start_ref,
        "end_ref": tokens[-1]["ref"] if tokens else units[-1].end_ref,
        "clause_ids": json.dumps(clause_ids),
        "context_source": "macula",
        "token_count": sum(item.token_count for item in units),
        "text": " ".join(item["surface"] for item in tokens),
        "first_rowid": first,
        "last_rowid": last,
    }


def _render_fallback(
    connection: sqlite3.Connection,
    row: sqlite3.Row,
    config: WindowConfig,
) -> dict[str, object]:
    """Render a fallback window around the occurrence's org verse."""
    book, chapter, verse = org_parts(row["ref_org"])
    low = max(1, verse - config.fallback_verses)
    high = verse + config.fallback_verses
    refs = [f"{book}.{chapter}.{number}" for number in range(low, high + 1)]
    placeholders = ", ".join("?" for _ in refs)
    tokens = connection.execute(
        f"""
        SELECT ref_org AS ref, surface FROM token
        WHERE corpus = ? AND ref_org IN ({placeholders})
        ORDER BY ref_org, word, id
        """,
        (row["corpus"], *refs),
    ).fetchall()
    return {
        "id": f"{row['corpus']}:{book}:f{chapter}.{verse}",
        "corpus": row["corpus"],
        "book": book,
        "start_ref": tokens[0]["ref"] if tokens else "",
        "end_ref": tokens[-1]["ref"] if tokens else "",
        "clause_ids": json.dumps([]),
        "context_source": "fallback",
        "token_count": len(tokens),
        "text": " ".join(item["surface"] for item in tokens),
        "first_rowid": None,
        "last_rowid": None,
    }


def _store_passage(connection: sqlite3.Connection, passage: dict[str, object]) -> None:
    """Persist one passage."""
    connection.execute(
        """
        INSERT OR REPLACE INTO passage
            (id, corpus, book, start_ref, end_ref, clause_ids, context_source,
             token_count, text, first_rowid, last_rowid)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            passage["id"],
            passage["corpus"],
            passage["book"],
            passage["start_ref"],
            passage["end_ref"],
            passage["clause_ids"],
            passage["context_source"],
            passage["token_count"],
            passage["text"],
            passage["first_rowid"],
            passage["last_rowid"],
        ),
    )


def build_passages(
    connection: sqlite3.Connection,
    config: WindowConfig | None = None,
) -> dict[str, int]:
    """Build and persist clause-unit passages for every mapped occurrence."""
    config = config or WindowConfig()
    connection.execute("DELETE FROM occurrence_passage")
    connection.execute("DELETE FROM passage")

    unit_config = UnitWindowConfig(
        min_tokens=config.min_tokens,
        max_tokens=config.max_tokens,
    )
    indexes = {
        corpus: load_units(connection, corpus)
        for corpus in ("hebrew_ot", "greek_nt")
    }

    passages: dict[str, dict[str, object]] = {}
    stats = {"mapped_occurrences": 0, "fallback_occurrences": 0, "passages": 0}
    rows = connection.execute(
        """
        SELECT t.occ_key, t.corpus, t.book, t.chapter, t.verse, tc.macula_rowid
        FROM token t JOIN token_clause tc ON t.occ_key = tc.occ_key
        WHERE tc.macula_rowid IS NOT NULL
        """
    ).fetchall()
    for row in rows:
        units = expand_units(
            indexes[row["corpus"]],
            row["macula_rowid"],
            unit_config,
        )
        if not units:
            continue
        passage = _render_units(connection, row["corpus"], row["book"], units)
        passages.setdefault(str(passage["id"]), passage)
        connection.execute(
            "INSERT OR REPLACE INTO occurrence_passage (occ_key, passage_id) VALUES (?, ?)",
            (row["occ_key"], passage["id"]),
        )
        stats["mapped_occurrences"] += 1

    unmapped = connection.execute(
        """
        SELECT t.occ_key, t.corpus, t.book, t.chapter, t.verse, t.ref_org
        FROM token t LEFT JOIN token_clause tc ON t.occ_key = tc.occ_key
        WHERE tc.macula_rowid IS NULL
          AND ((t.corpus = 'hebrew_ot' AND t.strong_base IN ('H7307', 'H7308'))
            OR (t.corpus = 'greek_nt' AND t.strong_base = 'G4151'))
        """
    ).fetchall()
    for row in unmapped:
        passage = _render_fallback(connection, row, config)
        passages.setdefault(str(passage["id"]), passage)
        connection.execute(
            "INSERT OR REPLACE INTO occurrence_passage (occ_key, passage_id) VALUES (?, ?)",
            (row["occ_key"], passage["id"]),
        )
        stats["fallback_occurrences"] += 1

    for passage in passages.values():
        _store_passage(connection, passage)
    connection.commit()
    stats["passages"] = len(passages)
    return stats
