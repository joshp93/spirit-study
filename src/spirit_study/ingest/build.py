"""Build the SQLite corpus from downloaded STEPBible files."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from spirit_study.config.paths import raw_dir
from spirit_study.ingest.stepbible.model import VariantReading
from spirit_study.ingest.stepbible.reader import iter_records
from spirit_study.ingest.stepbible.tagnt import parse_editions, parse_tagnt, parse_variant
from spirit_study.ingest.stepbible.tahot import parse_tahot
from spirit_study.store.db import connect, reset
from spirit_study.store.load import insert_editions, insert_tokens, insert_variants

BATCH_SIZE = 50_000
GREEK_FOCUS = "G4151"


def _load_tahot(path: Path, connection: sqlite3.Connection, batch_size: int) -> int:
    """Insert every TAHOT token and return the number of records read."""
    batch: list[tuple[object, ...]] = []
    count = 0
    for line_number, line, record, _fields in iter_records(path):
        token = parse_tahot(line, record, path.name, line_number)
        if token is None:
            continue
        batch.append(token.as_row())
        count += 1
        if len(batch) >= batch_size:
            insert_tokens(connection, batch)
            batch.clear()
    insert_tokens(connection, batch)
    return count


def _load_tagnt(
    path: Path,
    connection: sqlite3.Connection,
    batch_size: int,
) -> tuple[int, list[tuple[str, str | None, str]], list[VariantReading]]:
    """Insert TAGNT tokens and collect focus-token editions and variants."""
    batch: list[tuple[object, ...]] = []
    editions: list[tuple[str, str | None, str]] = []
    variants: list[VariantReading] = []
    count = 0
    for line_number, line, record, fields in iter_records(path):
        token = parse_tagnt(line, record, path.name, line_number)
        if token is None:
            continue
        batch.append(token.as_row())
        count += 1
        if token.strong_base == GREEK_FOCUS:
            edition_field = fields[5] if len(fields) > 5 else ""
            for name, displacement in parse_editions(edition_field):
                editions.append((name, displacement, token.occ_key))
        if token.strong_base != GREEK_FOCUS:
            variant = parse_variant(record, line)
            if variant is not None and variant.strong_base == GREEK_FOCUS:
                variants.append(variant)
        if len(batch) >= batch_size:
            insert_tokens(connection, batch)
            batch.clear()
    insert_tokens(connection, batch)
    return count, editions, variants


def build_database(source_dir: Path | None = None, db_path: Path | None = None) -> dict[str, int]:
    """Rebuild the corpus database and return load totals."""
    source = source_dir or raw_dir() / "stepbible"
    connection = connect(db_path)
    reset(connection)
    tokens = 0
    editions: list[tuple[str, str | None, str]] = []
    variants: list[VariantReading] = []
    for path in sorted(source.glob("TAHOT*.txt")):
        tokens += _load_tahot(path, connection, BATCH_SIZE)
    for path in sorted(source.glob("TAGNT*.txt")):
        count, file_editions, file_variants = _load_tagnt(path, connection, BATCH_SIZE)
        tokens += count
        editions.extend(file_editions)
        variants.extend(file_variants)
    insert_editions(connection, editions)
    insert_variants(connection, variants)
    connection.commit()
    connection.close()
    return {"tokens": tokens, "editions": len(editions), "variants": len(variants)}
