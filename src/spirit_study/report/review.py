"""Generate a self-contained HTML review of context windows and run output."""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from spirit_study.report.review_page import render_page
from spirit_study.report.run_review import build_run_payloads

REF_RE = re.compile(r"^(\S+)\s+(\d+):(\d+)!")
MACULA_REF = re.compile(r"^(\S+)\s+(\d+):(\d+)(?:!\d+)?$")
STEPBIBLE_REF = re.compile(r"^(\S+)\.(\d+)\.(\d+)$")

SENSE_NOTES = [
    {"label": "H7307G", "text": "spirit — the divine or animating spirit"},
    {"label": "H7307H", "text": "breath / wind — physical breath or moving air"},
    {"label": "H7307I", "text": "side — architectural or topographical use (subdivision 3)"},
    {"label": "H7307J", "text": "temper — disposition or frame of mind (subdivision 4)"},
    {"label": "H7308", "text": "spirit — Aramaic cognate, no subdivision"},
    {"label": "G4151G", "text": "spirit — the divine Spirit"},
    {"label": "G4151H", "text": "breath / wind — physical breath or wind"},
]

METHOD_NOTES = {
    "macula": "Direct match: the occurrence aligned to a Macula token in its verse.",
    "nearest": "Nearest match: the occurrence did not align, so the closest aligned token in the verse was used; confidence is halved.",
    "sentence_only": "Sentence fallback: no token in the verse aligned, so the verse's Macula sentence was used; confidence is zero.",
    "unmapped": "No mapping: the window falls back to ±3 verses around the occurrence.",
}

CONTEXT_NOTES = {
    "macula": "Clause-unit window: expanded outward from the focus clause, balanced on both sides.",
    "fallback": "Verse fallback: a ±3-verse window built from the STEPBible text.",
}

OCCURRENCE_SQL = """
SELECT t.occ_key, t.corpus, t.book, t.chapter, t.verse, t.word, t.ref,
       t.surface, t.transliteration, t.gloss, t.morphology,
       t.strong_base, t.strong_disambig, t.normalized,
       tc.clause_id, tc.confidence, tc.method, tc.macula_rowid,
       op.passage_id, p.start_ref, p.end_ref, p.token_count,
       p.context_source, p.first_rowid, p.last_rowid, p.text
FROM token t
JOIN occurrence_passage op ON op.occ_key = t.occ_key
JOIN passage p ON p.id = op.passage_id
LEFT JOIN token_clause tc ON tc.occ_key = t.occ_key
WHERE (t.corpus = 'hebrew_ot' AND t.strong_base IN ('H7307', 'H7308'))
   OR (t.corpus = 'greek_nt' AND t.strong_base = 'G4151')
ORDER BY t.corpus, t.book, t.chapter, t.verse, t.word
"""


def _parse_ref(value: str) -> tuple[str, int, int] | None:
    """Parse a Macula or STEPBible reference into a book, chapter and verse."""
    macula = MACULA_REF.match(value)
    if macula is not None:
        return macula.group(1), int(macula.group(2)), int(macula.group(3))
    stepbible = STEPBIBLE_REF.match(value)
    if stepbible is not None:
        return stepbible.group(1), int(stepbible.group(2)), int(stepbible.group(3))
    return None


def _org_verses(
    connection: sqlite3.Connection,
    book: str,
    start_ref: str,
    end_ref: str,
    first_rowid: int | None,
    last_rowid: int | None,
) -> list[tuple[str, int, int]]:
    """Return the original-language verses covered by a passage."""
    start = _parse_ref(start_ref)
    end = _parse_ref(end_ref)
    if start is None or end is None:
        return []
    if first_rowid is not None and last_rowid is not None:
        rows = connection.execute(
            """
            SELECT DISTINCT chapter, verse FROM macula_token
            WHERE rowid BETWEEN ? AND ?
            ORDER BY chapter, verse
            """,
            (first_rowid, last_rowid),
        ).fetchall()
        return [(book, int(row["chapter"]), int(row["verse"])) for row in rows]
    return [(book, start[1], verse) for verse in range(max(1, start[2]), max(1, end[2]) + 1)]


def _web_verses(
    connection: sqlite3.Connection,
    book: str,
    start_ref: str,
    end_ref: str,
    translation: str,
    first_rowid: int | None = None,
    last_rowid: int | None = None,
) -> list[list[object]]:
    """Return WEB verses covering the passage range, mapped through versification."""
    from spirit_study.ingest.versification import to_english

    seen: set[tuple[str, int, int]] = set()
    verses: list[list[object]] = []
    for org_book, chapter, verse in _org_verses(
        connection, book, start_ref, end_ref, first_rowid, last_rowid
    ):
        english_book, english_chapter, english_verse = to_english(
            connection, org_book, chapter, verse
        )
        if english_verse == 0:
            continue
        key = (english_book, english_chapter, english_verse)
        if key in seen:
            continue
        seen.add(key)
        row = connection.execute(
            """
            SELECT text FROM verse_text
            WHERE translation = ? AND book = ? AND chapter = ? AND verse = ?
            """,
            (translation, english_book, english_chapter, english_verse),
        ).fetchone()
        if row is None:
            row = connection.execute(
                """
                SELECT text FROM verse_text
                WHERE translation = ? AND book = ? AND chapter = ? AND verse = ?
                """,
                (translation, org_book, chapter, verse),
            ).fetchone()
        if row is not None:
            verses.append([english_chapter, english_verse, row["text"]])
    return verses


def _passage_payload(
    connection: sqlite3.Connection,
    row: sqlite3.Row,
    translation: str,
) -> dict[str, object]:
    """Build one passage payload, including tokens and WEB verses."""
    if row["first_rowid"] is not None and row["last_rowid"] is not None:
        tokens = connection.execute(
            """
            SELECT rowid, ref, surface FROM macula_token
            WHERE rowid BETWEEN ? AND ?
            ORDER BY rowid
            """,
            (row["first_rowid"], row["last_rowid"]),
        ).fetchall()
        token_rows = [[t["rowid"], t["ref"], t["surface"]] for t in tokens]
    else:
        token_rows = [[None, "", part] for part in str(row["text"]).split()]
    return {
        "s": row["start_ref"],
        "e": row["end_ref"],
        "n": row["token_count"],
        "src": row["context_source"],
        "t": token_rows,
        "w": _web_verses(
            connection,
            row["book"],
            row["start_ref"],
            row["end_ref"],
            translation,
            row["first_rowid"],
            row["last_rowid"],
        ),
    }


def build_payload(
    connection: sqlite3.Connection,
    translation: str = "WEB",
    run_paths: tuple[Path, ...] | list[Path] = (),
) -> dict[str, object]:
    """Build the JSON payload embedded in the review page.

    Args:
        connection: Open corpus database connection.
        translation: English translation used for orientation text.
        run_paths: Prepared run directories to include in the run views.

    Returns:
        The corpus and run payload.
    """
    rows = connection.execute(OCCURRENCE_SQL).fetchall()
    occurrences: list[dict[str, object]] = []
    passages: dict[str, dict[str, object]] = {}
    books: set[str] = set()
    methods: set[str] = set()
    senses: set[str] = set()

    for row in rows:
        books.add(row["book"])
        methods.add(row["method"] or "unmapped")
        if row["strong_disambig"]:
            senses.add(row["strong_disambig"])
        passage_id = row["passage_id"]
        if passage_id not in passages:
            passages[passage_id] = _passage_payload(connection, row, translation)
        occurrences.append(
            {
                "k": row["occ_key"],
                "r": row["ref"],
                "c": row["corpus"],
                "b": row["book"],
                "ch": row["chapter"],
                "v": row["verse"],
                "s": row["surface"],
                "tr": row["transliteration"],
                "g": row["gloss"],
                "m": row["morphology"],
                "st": row["strong_base"],
                "se": row["strong_disambig"],
                "cl": row["clause_id"],
                "cf": row["confidence"],
                "me": row["method"],
                "p": passage_id,
                "fr": row["macula_rowid"],
            }
        )

    return {
        "generated": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "translation": translation,
        "occurrences": occurrences,
        "passages": passages,
        "books": sorted(books),
        "methods": sorted(methods),
        "senses": sorted(senses),
        "sense_notes": SENSE_NOTES,
        "method_notes": METHOD_NOTES,
        "context_notes": CONTEXT_NOTES,
        "runs": build_run_payloads([Path(path) for path in run_paths]),
    }


def generate_review(
    connection: sqlite3.Connection,
    output_path: Path,
    translation: str = "WEB",
    run_paths: tuple[Path, ...] | list[Path] = (),
) -> dict[str, object]:
    """Write the self-contained review page and return summary statistics.

    Args:
        connection: Open corpus database connection.
        output_path: Destination HTML file.
        translation: English translation used for orientation text.
        run_paths: Prepared run directories to include in the run views.

    Returns:
        Path, corpus counts, run counts and page size.
    """
    payload = build_payload(connection, translation, run_paths)
    html = render_page(payload)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    runs = payload["runs"]
    return {
        "path": str(output_path),
        "occurrences": len(payload["occurrences"]),
        "passages": len(payload["passages"]),
        "runs": len(runs),
        "findings": sum(len(run["findings"]) for run in runs),
        "questions": sum(len(run["questions"]) for run in runs),
        "consultations": sum(len(run["consultations"]) for run in runs),
        "bytes": len(html.encode("utf-8")),
    }
