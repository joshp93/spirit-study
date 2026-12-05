"""Download and verify corpus source files."""

from __future__ import annotations

import hashlib
import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from spirit_study.config.paths import raw_dir

STEPBIBLE_REPO = "https://raw.githubusercontent.com/STEPBible/STEPBible-Data/master"
STEPBIBLE_DIR = "Translators Amalgamated OT+NT"
STEPBIBLE_LICENCE = "CC BY 4.0"

STEPBIBLE_FILES = (
    "TAHOT Gen-Deu - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt",
    "TAHOT Jos-Est - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt",
    "TAHOT Job-Sng - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt",
    "TAHOT Isa-Mal - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt",
    "TAGNT Mat-Jhn - Translators Amalgamated Greek NT - STEPBible.org CC-BY.txt",
    "TAGNT Act-Rev - Translators Amalgamated Greek NT - STEPBible.org CC-BY.txt",
)


@dataclass(frozen=True)
class SourceFile:
    """A remote corpus file and its licence."""

    name: str
    url: str
    licence: str


def sha256_of(path: Path) -> str:
    """Return the hexadecimal SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stepbible_sources() -> tuple[SourceFile, ...]:
    """Return the STEPBible files required for the base spine."""
    directory = urllib.parse.quote(STEPBIBLE_DIR)
    return tuple(
        SourceFile(
            name=name,
            url=f"{STEPBIBLE_REPO}/{directory}/{urllib.parse.quote(name)}",
            licence=STEPBIBLE_LICENCE,
        )
        for name in STEPBIBLE_FILES
    )


def download_file(source: SourceFile, destination: Path) -> dict[str, object]:
    """Download one source file unless it is already present, and return its manifest record."""
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(source.url) as response, destination.open("wb") as handle:
            while chunk := response.read(1024 * 1024):
                handle.write(chunk)
    return {
        "name": source.name,
        "url": source.url,
        "licence": source.licence,
        "bytes": destination.stat().st_size,
        "sha256": sha256_of(destination),
        "retrieved_at": datetime.now(UTC).isoformat(),
    }


def fetch_stepbible(destination: Path | None = None) -> list[dict[str, object]]:
    """Download every STEPBible source and write ``manifest.json``."""
    target = destination or raw_dir() / "stepbible"
    target.mkdir(parents=True, exist_ok=True)
    records = [download_file(source, target / source.name) for source in stepbible_sources()]
    manifest = target / "manifest.json"
    manifest.write_text(json.dumps(records, indent=2), encoding="utf-8")
    return records
