"""Ingest early witnesses, build coverage tables and align them to the base spine."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from spirit_study.context.windows import org_parts
from spirit_study.ingest.download import (
    CNTR_ATTRIBUTION,
    CNTR_LICENCE,
    DSS_ATTRIBUTION,
    DSS_LICENCE,
    VERSIFICATION_ATTRIBUTION,
    VERSIFICATION_LICENCE,
)
from spirit_study.ingest.witnesses.cntr import read_cntr_file
from spirit_study.ingest.witnesses.dss import DSSScroll, load_dss
from spirit_study.text.alignment import align_tokens, similarity

DEFAULT_MIN_CONFIDENCE = 0.5
FOCUS_MIN_SIMILARITY = 0.7
ABSENCE_MIN_CONFIDENCE = 0.7
FOCUS_WINDOW = 3

CNTR_NAMES = {
    "01": "Codex Sinaiticus",
    "02": "Codex Alexandrinus",
    "03": "Codex Vaticanus",
    "04": "Codex Ephraemi Rescriptus",
    "05": "Codex Bezae",
    "06": "Codex Claromontanus",
    "P52": "Papyrus 52",
    "P66": "Papyrus 66",
    "P75": "Papyrus 75",
}

CNTR_DATES = {
    "01": "4th century",
    "02": "5th century",
    "03": "4th century",
    "04": "5th century",
    "05": "5th century",
    "P52": "c. 125",
    "P66": "c. 200",
    "P75": "c. 200",
}

VARIANT_VERSES = (
    ("Mat", 6, 13, 13, "doxology", "Lord's Prayer doxology absent from early witnesses"),
    ("Mat", 17, 21, 21, "synoptic-addition", "verse absent from early witnesses"),
    ("Mat", 18, 11, 11, "synoptic-addition", "verse absent from early witnesses"),
    ("Mat", 23, 14, 14, "synoptic-addition", "verse absent from early witnesses"),
    ("Mrk", 9, 44, 46, "synoptic-addition", "verses absent from early witnesses"),
    ("Mrk", 11, 26, 26, "synoptic-addition", "verse absent from early witnesses"),
    ("Mrk", 15, 28, 28, "synoptic-addition", "verse absent from early witnesses"),
    ("Mrk", 16, 9, 20, "long-ending", "long ending not in Sinaiticus or Vaticanus"),
    ("Luk", 22, 43, 44, "bloody-sweat", "verses disputed in early witnesses"),
    ("Luk", 23, 34, 34, "intercession", "first half of the verse disputed"),
    ("Jhn", 5, 3, 4, "bethesda", "pool detail disputed in early witnesses"),
    ("Jhn", 7, 53, 53, "pericope-adulterae", "pericope absent from early witnesses"),
    ("Jhn", 8, 1, 11, "pericope-adulterae", "pericope absent from early witnesses"),
    ("Act", 8, 37, 37, "confession", "verse absent from early witnesses"),
    ("Act", 20, 28, 28, "christology", "church of God / church of the Lord"),
    ("Rom", 16, 24, 24, "doxology", "verse displaced or absent"),
    ("1Co", 14, 34, 35, "interpolation", "verses disputed in early witnesses"),
    ("1Ti", 3, 16, 16, "christology", "θεός / ὅς reading"),
    ("1Jn", 5, 7, 8, "comma-johanneum", "Trinitarian comma absent from early witnesses"),
    ("Rev", 1, 11, 11, "addition", "Alpha and Omega phrase disputed"),
)


def clear_witness_data(connection: sqlite3.Connection) -> None:
    """Remove witness rows so a rebuild is idempotent."""
    connection.executescript(
        """
        DELETE FROM witness_alignment;
        DELETE FROM witness_coverage;
        DELETE FROM witness_token;
        DELETE FROM witness_verse;
        DELETE FROM witness;
        """
    )
    connection.commit()


def register_sources(connection: sqlite3.Connection) -> None:
    """Record source provenance and licence metadata."""
    rows = [
        (
            "stepbible",
            "STEPBible TAHOT/TAGNT",
            "CC BY 4.0",
            "STEPBible.org",
            None,
        ),
        (
            "macula",
            "Macula Hebrew and Greek clause trees",
            "CC BY 4.0",
            "Clear Bible",
            None,
        ),
        (
            "web",
            "World English Bible",
            "Public domain",
            "eBible.org",
            None,
        ),
        (
            "cntr",
            "CNTR electronic transcriptions",
            CNTR_LICENCE,
            CNTR_ATTRIBUTION,
            "https://github.com/Center-for-New-Testament-Restoration/transcriptions",
        ),
        (
            "dss",
            "CACCHT Dead Sea Scrolls Text-Fabric dataset",
            DSS_LICENCE,
            DSS_ATTRIBUTION,
            "https://github.com/ETCBC/dss",
        ),
        (
            "versification",
            "Copenhagen Alliance versification specification",
            VERSIFICATION_LICENCE,
            VERSIFICATION_ATTRIBUTION,
            "https://github.com/Copenhagen-Alliance/versification-specification",
        ),
    ]
    connection.executemany(
        """
        INSERT OR REPLACE INTO source (id, name, licence, attribution, url)
        VALUES (?, ?, ?, ?, ?)
        """,
        rows,
    )
    connection.commit()


def load_variant_verses(connection: sqlite3.Connection) -> dict[str, int]:
    """Insert the curated variant-sensitive verse flags."""
    connection.execute("DELETE FROM variant_verse")
    connection.executemany(
        """
        INSERT OR REPLACE INTO variant_verse
            (book, chapter, verse_start, verse_end, category, reason)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        VARIANT_VERSES,
    )
    connection.commit()
    return {"verses": len(VARIANT_VERSES)}


def _focus_verses(connection: sqlite3.Connection, corpus: str) -> set[tuple[str, int, int]]:
    """Return the verses that contain a focus occurrence."""
    rows = connection.execute(
        """
        SELECT DISTINCT ref_org FROM token
        WHERE corpus = ? AND strong_base IN ('H7307', 'H7308', 'G4151')
        """,
        (corpus,),
    ).fetchall()
    return {org_parts(row["ref_org"]) for row in rows}


def _ingest_cntr_file(
    connection: sqlite3.Connection,
    path: Path,
    focus: set[tuple[str, int, int]],
) -> dict[str, int]:
    """Ingest one CNTR transcription file."""
    siglum = path.stem
    witness_id = f"cntr:{siglum}"
    connection.execute(
        """
        INSERT OR REPLACE INTO witness
            (id, source_id, siglum, name, kind, witness_class, date_text, language,
             coverage_note, notes)
        VALUES (?, 'cntr', ?, ?, 'greek_nt', 'class 1', ?, 'greek', ?, ?)
        """,
        (
            witness_id,
            siglum,
            CNTR_NAMES.get(siglum, f"CNTR {siglum}"),
            CNTR_DATES.get(siglum, "class 1 (to AD 400)"),
            "Coverage is reconstructed from the transcription; a missing verse is not an absence.",
            "CNTR Manuscript Encoding Specification",
        ),
    )

    counts = {"verses": 0, "tokens": 0, "focus_tokens": 0}
    for verse in read_cntr_file(path):
        key = (verse.book, verse.chapter, verse.verse)
        text = verse.text if key in focus else None
        connection.execute(
            """
            INSERT OR REPLACE INTO witness_verse
                (witness_id, book, chapter, verse, status, token_count, text)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                witness_id,
                verse.book,
                verse.chapter,
                verse.verse,
                verse.status,
                verse.token_count,
                text,
            ),
        )
        counts["verses"] += 1
        if key in focus and verse.status != "absent":
            for index, token in enumerate(verse.tokens, start=1):
                connection.execute(
                    """
                    INSERT OR REPLACE INTO witness_token
                        (witness_id, book, chapter, verse, word, surface, normalized,
                         supplied, damaged, focus_lexeme)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        witness_id,
                        verse.book,
                        verse.chapter,
                        verse.verse,
                        index,
                        token.surface,
                        token.normalized,
                        int(token.supplied),
                        int(token.damaged),
                        int(is_focus_reading("greek_nt", token.normalized)),
                    ),
                )
                counts["focus_tokens"] += 1
        counts["tokens"] += verse.token_count
    return counts


def ingest_cntr(
    connection: sqlite3.Connection,
    directory: Path,
) -> dict[str, int]:
    """Ingest every CNTR class 1 transcription in ``directory``."""
    focus = _focus_verses(connection, "greek_nt")
    totals = {"files": 0, "verses": 0, "tokens": 0, "focus_tokens": 0}
    for path in sorted((directory / "class 1").glob("*.txt")):
        if path.name.lower() in {"readme.txt", "license.md"}:
            continue
        counts = _ingest_cntr_file(connection, path, focus)
        totals["files"] += 1
        for key in ("verses", "tokens", "focus_tokens"):
            totals[key] += counts[key]
        connection.commit()
    return totals


def _ingest_dss_scroll(
    connection: sqlite3.Connection,
    scroll: DSSScroll,
    focus: set[tuple[str, int, int]],
) -> dict[str, int]:
    """Ingest one DSS scroll."""
    witness_id = f"dss:{scroll.scroll}"
    connection.execute(
        """
        INSERT OR REPLACE INTO witness
            (id, source_id, siglum, name, kind, witness_class, date_text, language,
             coverage_note, notes)
        VALUES (?, 'dss', ?, ?, 'hebrew_ot', 'DSS', 'Second Temple period',
                'Hebrew/Aramaic', ?, ?)
        """,
        (
            witness_id,
            scroll.scroll,
            scroll.scroll,
            "Fragmentary: a missing word or verse is a lacuna, never an absence.",
            "ETCBC CACCHT Text-Fabric dataset",
        ),
    )
    counts = {"verses": 0, "tokens": 0, "focus_tokens": 0}
    for (book, chapter, verse), words in scroll.verses.items():
        key = (book, chapter, verse)
        text = " ".join(word.surface for word in words)
        connection.execute(
            """
            INSERT OR REPLACE INTO witness_verse
                (witness_id, book, chapter, verse, status, token_count, text)
            VALUES (?, ?, ?, ?, 'lacunose', ?, ?)
            """,
            (witness_id, book, chapter, verse, len(words), text),
        )
        counts["verses"] += 1
        counts["tokens"] += len(words)
        if key in focus:
            for index, word in enumerate(words, start=1):
                connection.execute(
                    """
                    INSERT OR REPLACE INTO witness_token
                        (witness_id, book, chapter, verse, word, surface, normalized,
                         supplied, damaged, focus_lexeme)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        witness_id,
                        book,
                        chapter,
                        verse,
                        index,
                        word.surface,
                        word.normalized,
                        int(any(marker in word.surface for marker in "[]()<>")),
                        word.focus_lexeme,
                    ),
                )
                counts["focus_tokens"] += 1
    return counts


def ingest_dss(connection: sqlite3.Connection, directory: Path) -> dict[str, int]:
    """Ingest every biblical DSS scroll containing the focus lexeme."""
    focus = _focus_verses(connection, "hebrew_ot")
    totals = {"scrolls": 0, "verses": 0, "tokens": 0, "focus_tokens": 0}
    for scroll in load_dss(directory):
        counts = _ingest_dss_scroll(connection, scroll, focus)
        totals["scrolls"] += 1
        for key in ("verses", "tokens", "focus_tokens"):
            totals[key] += counts[key]
        connection.commit()
    return totals


def build_coverage(connection: sqlite3.Connection) -> dict[str, int]:
    """Aggregate witness verse status into a per-chapter coverage table."""
    connection.execute("DELETE FROM witness_coverage")
    connection.execute(
        """
        INSERT INTO witness_coverage
            (witness_id, book, chapter, verses_present, verses_lacunose,
             verses_absent, verses_total)
        SELECT witness_id, book, chapter,
               SUM(CASE WHEN status = 'present' THEN 1 ELSE 0 END),
               SUM(CASE WHEN status = 'lacunose' THEN 1 ELSE 0 END),
               SUM(CASE WHEN status = 'absent' THEN 1 ELSE 0 END),
               COUNT(*)
        FROM witness_verse
        GROUP BY witness_id, book, chapter
        """
    )
    connection.commit()
    rows = connection.execute("SELECT COUNT(*) FROM witness_coverage").fetchone()[0]
    return {"rows": int(rows)}


def is_focus_reading(corpus: str, normalized: str) -> bool:
    """Return whether a witness token carries the focus lexeme."""
    if corpus == "greek_nt":
        return normalized.startswith("πνευμ") or normalized.startswith("πν")
    return "רוח" in normalized


def _row_focus_lexeme(row: sqlite3.Row) -> bool:
    """Return the focus-lexeme flag for a witness token row."""
    try:
        return bool(row["focus_lexeme"])
    except (IndexError, KeyError):
        return False


def _lexeme_similarity(corpus: str, left: str, right: str) -> float:
    """Return full similarity when both tokens carry the focus lexeme."""
    if is_focus_reading(corpus, left) and is_focus_reading(corpus, right):
        return 1.0
    return similarity(left, right)


def _focus_match(
    corpus: str,
    base_token: str,
    witness_tokens: list[sqlite3.Row],
    mapped: tuple[int, ...] | None,
    expected_index: int,
    base_total: int,
    witness_total: int,
) -> tuple[tuple[int, ...] | None, float]:
    """Find the best local witness match for one focus token."""
    candidates: set[int] = set()
    if mapped:
        for position in mapped:
            start = max(0, position - FOCUS_WINDOW)
            end = min(witness_total, position + FOCUS_WINDOW + 1)
            candidates.update(range(start, end))
    else:
        expected = round(expected_index * (witness_total - 1) / max(1, base_total - 1))
        candidates.update(
            range(max(0, expected - FOCUS_WINDOW), min(witness_total, expected + FOCUS_WINDOW + 1))
        )
    best_position: int | None = None
    best_similarity = 0.0
    for position in candidates:
        token = witness_tokens[position]
        score = (
            1.0
            if _row_focus_lexeme(token)
            else _lexeme_similarity(corpus, base_token, token["normalized"])
        )
        if score > best_similarity:
            best_similarity = score
            best_position = position
    if best_position is not None and best_similarity >= FOCUS_MIN_SIMILARITY:
        return (best_position,), best_similarity
    if mapped:
        joined = "".join(witness_tokens[position]["normalized"] for position in mapped)
        joined_similarity = _lexeme_similarity(corpus, base_token, joined)
        if joined_similarity >= FOCUS_MIN_SIMILARITY:
            return mapped, joined_similarity
    return None, best_similarity


def _coverage_state(
    witness_id: str,
    book: str,
    chapter: int,
    chapters: set[tuple[str, str, int]],
    books: set[tuple[str, str]],
) -> str:
    """Classify a missing witness verse as covered-but-lacunose or not covered."""
    if (witness_id, book, chapter) in chapters or (witness_id, book) in books:
        return "lacuna"
    return "not_covered"


def align_witnesses(
    connection: sqlite3.Connection,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
) -> dict[str, int]:
    """Align every focus occurrence to every relevant witness and record the reading."""
    connection.execute("DELETE FROM witness_alignment")

    focus_rows = connection.execute(
        """
        SELECT occ_key, corpus, ref_org, word, id
        FROM token
        WHERE (corpus = 'hebrew_ot' AND strong_base IN ('H7307', 'H7308'))
           OR (corpus = 'greek_nt' AND strong_base = 'G4151')
        ORDER BY corpus, ref_org, word, id
        """
    ).fetchall()
    verses: dict[tuple[str, str, int, int], list[sqlite3.Row]] = {}
    for row in focus_rows:
        book, chapter, verse = org_parts(row["ref_org"])
        key = (row["corpus"], book, chapter, verse)
        verses.setdefault(key, []).append(row)

    witnesses = {
        "greek_nt": connection.execute(
            "SELECT id FROM witness WHERE kind = 'greek_nt' ORDER BY id"
        ).fetchall(),
        "hebrew_ot": connection.execute(
            "SELECT id FROM witness WHERE kind = 'hebrew_ot' ORDER BY id"
        ).fetchall(),
    }
    coverage_chapters = {
        (row["witness_id"], row["book"], row["chapter"])
        for row in connection.execute("SELECT witness_id, book, chapter FROM witness_coverage")
    }
    coverage_books = {
        (row["witness_id"], row["book"])
        for row in connection.execute("SELECT DISTINCT witness_id, book FROM witness_coverage")
    }

    stats = {
        "aligned": 0,
        "gap": 0,
        "excluded": 0,
        "absent": 0,
        "lacuna": 0,
        "not_covered": 0,
        "agrees": 0,
        "variant": 0,
        "unknown": 0,
    }
    for (corpus, book, chapter, verse), focus in verses.items():
        base = connection.execute(
            """
            SELECT occ_key, word, normalized FROM token
            WHERE corpus = ? AND ref_org = ?
            ORDER BY word, id
            """,
            (corpus, f"{book}.{chapter}.{verse}"),
        ).fetchall()
        base_index = {row["occ_key"]: index for index, row in enumerate(base)}
        span = {row["witness_id"]: row["status"] for row in connection.execute(
            """
            SELECT wv.witness_id, wv.status
            FROM witness_verse wv JOIN witness w ON w.id = wv.witness_id
            WHERE w.kind = ? AND wv.book = ? AND wv.chapter = ? AND wv.verse = ?
            """,
            (corpus, book, chapter, verse),
        )}

        for witness in witnesses[corpus]:
            witness_id = witness["id"]
            status = span.get(witness_id)
            alignment = None
            tokens: list[sqlite3.Row] = []
            method = "not_covered"
            confidence = 0.0
            if status is None:
                method = _coverage_state(
                    witness_id, book, chapter, coverage_chapters, coverage_books
                )
            elif status == "absent":
                method = "absent"
                confidence = 1.0
            elif status in {"present", "lacunose"}:
                tokens = connection.execute(
                    """
                    SELECT id, word, normalized, focus_lexeme FROM witness_token
                    WHERE witness_id = ? AND book = ? AND chapter = ? AND verse = ?
                    ORDER BY word
                    """,
                    (witness_id, book, chapter, verse),
                ).fetchall()
                if not tokens:
                    method = "lacuna"
                else:
                    alignment = align_tokens(
                        [row["normalized"] for row in base],
                        [row["normalized"] for row in tokens],
                    )
                    confidence = alignment.confidence
                    method = "excluded" if confidence < min_confidence else "aligned"

            for item in focus:
                reading = "unknown"
                witness_token_id = None
                item_method = method
                if method == "absent":
                    reading = "absent"
                elif method == "aligned" and alignment is not None:
                    index = base_index[item["occ_key"]]
                    mapped = alignment.witness_positions(index)
                    positions, _score = _focus_match(
                        corpus,
                        base[index]["normalized"],
                        tokens,
                        mapped,
                        index,
                        len(base),
                        len(tokens),
                    )
                    if positions is not None:
                        witness_token_id = tokens[positions[0]]["id"]
                        matched = "".join(tokens[position]["normalized"] for position in positions)
                        carries_focus = any(
                            _row_focus_lexeme(tokens[position]) for position in positions
                        ) or is_focus_reading(corpus, matched)
                        reading = "agrees" if carries_focus else "variant"
                    elif (
                        status == "present"
                        and mapped is None
                        and confidence >= ABSENCE_MIN_CONFIDENCE
                    ):
                        reading = "absent"
                        item_method = "gap"
                    elif status == "lacunose":
                        reading = "unknown"
                        item_method = "lacuna"
                    else:
                        reading = "unknown"
                        item_method = "excluded"
                connection.execute(
                    """
                    INSERT OR REPLACE INTO witness_alignment
                        (witness_id, base_occ_key, witness_token_id, confidence,
                         method, reading, notes)
                    VALUES (?, ?, ?, ?, ?, ?, NULL)
                    """,
                    (
                        witness_id,
                        item["occ_key"],
                        witness_token_id,
                        round(confidence, 4),
                        item_method,
                        reading,
                    ),
                )
                stats[item_method] = stats.get(item_method, 0) + 1
                stats[reading] = stats.get(reading, 0) + 1

    connection.commit()
    return stats


def witness_summary(connection: sqlite3.Connection) -> list[dict[str, object]]:
    """Return per-witness counts of coverage and alignment outcomes."""
    rows = connection.execute(
        """
        SELECT w.id, w.name, w.kind, w.witness_class,
               (SELECT COUNT(*) FROM witness_verse wv WHERE wv.witness_id = w.id) AS verses,
               (SELECT COUNT(*) FROM witness_verse wv
                WHERE wv.witness_id = w.id AND wv.status = 'present') AS present,
               (SELECT COUNT(*) FROM witness_verse wv
                WHERE wv.witness_id = w.id AND wv.status = 'lacunose') AS lacunose,
               (SELECT COUNT(*) FROM witness_alignment wa
                WHERE wa.witness_id = w.id AND wa.reading = 'agrees') AS agrees,
               (SELECT COUNT(*) FROM witness_alignment wa
                WHERE wa.witness_id = w.id AND wa.reading = 'variant') AS variant,
               (SELECT COUNT(*) FROM witness_alignment wa
                WHERE wa.witness_id = w.id AND wa.method = 'excluded') AS excluded
        FROM witness w
        ORDER BY w.kind, w.id
        """
    ).fetchall()
    return [dict(row) for row in rows]


def confidence_histogram(connection: sqlite3.Connection) -> list[dict[str, object]]:
    """Return alignment counts in confidence bands."""
    rows = connection.execute(
        """
        SELECT CASE
                   WHEN confidence >= 0.9 THEN '0.90-1.00'
                   WHEN confidence >= 0.75 THEN '0.75-0.89'
                   WHEN confidence >= 0.5 THEN '0.50-0.74'
                   WHEN confidence > 0.0 THEN '0.01-0.49'
                   ELSE '0.00'
               END AS band,
               COUNT(*) AS n
        FROM witness_alignment
        GROUP BY band
        ORDER BY band DESC
        """
    ).fetchall()
    return [dict(row) for row in rows]


def coverage_summary(connection: sqlite3.Connection) -> list[dict[str, object]]:
    """Return coverage totals by book for one witness or all witnesses."""
    rows = connection.execute(
        """
        SELECT book,
               COUNT(DISTINCT witness_id) AS witnesses,
               SUM(verses_present) AS present,
               SUM(verses_lacunose) AS lacunose,
               SUM(verses_absent) AS absent
        FROM witness_coverage
        GROUP BY book
        ORDER BY book
        """
    ).fetchall()
    return [dict(row) for row in rows]
