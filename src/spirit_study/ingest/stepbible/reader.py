"""Streaming reader for STEPBible tab-separated files."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from spirit_study.text.refs import RecordId, parse_record_id


def iter_records(path: Path) -> Iterator[tuple[int, str, RecordId, list[str]]]:
    """Yield ``(line_number, line, record, fields)`` for every word record."""
    with path.open(encoding="utf-8-sig") as handle:
        for line_number, raw in enumerate(handle, start=1):
            line = raw.rstrip("\r\n")
            if not line or line.startswith("#"):
                continue
            fields = line.split("\t")
            record = parse_record_id(fields[0])
            if record is None:
                continue
            yield line_number, line, record, fields
