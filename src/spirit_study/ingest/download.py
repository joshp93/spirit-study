"""Download and verify corpus source files."""

from __future__ import annotations

import hashlib
import json
import tarfile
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


CNTR_TARBALL = (
    "https://codeload.github.com/Center-for-New-Testament-Restoration/"
    "transcriptions/tar.gz/refs/heads/main"
)
CNTR_LICENCE = "CC BY-SA 4.0"
CNTR_ATTRIBUTION = "Copyright (c) 2020-2026 Alan Bunning / Center for New Testament Restoration"

DSS_BASE = "https://raw.githubusercontent.com/ETCBC/dss/master/tf/2.0.5"
DSS_FILES = (
    "otype.tf",
    "book.tf",
    "chapter.tf",
    "verse.tf",
    "scroll.tf",
    "biblical.tf",
    "full.tf",
    "lex.tf",
    "oslots.tf",
)
DSS_LICENCE = "CC BY-NC 4.0"
DSS_ATTRIBUTION = "CACCHT Dead Sea Scrolls dataset, ETCBC; transcriptions by Martin G. Abegg, Jr."

VERSIFICATION_BASE = (
    "https://raw.githubusercontent.com/Copenhagen-Alliance/"
    "versification-specification/master/versification-mappings/standard-mappings"
)
VERSIFICATION_FILES = ("eng.json", "org.json")
VERSIFICATION_LICENCE = "CC BY 4.0"
VERSIFICATION_ATTRIBUTION = "Copenhagen Alliance Versification Working Group"


def download_url(url: str, destination: Path) -> dict[str, object]:
    """Download ``url`` to ``destination`` unless it already exists, and return its record."""
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(url, headers={"User-Agent": "spirit-study"})
        with urllib.request.urlopen(request) as response, destination.open("wb") as handle:
            while chunk := response.read(1024 * 1024):
                handle.write(chunk)
    return {
        "name": destination.name,
        "url": url,
        "bytes": destination.stat().st_size,
        "sha256": sha256_of(destination),
        "retrieved_at": datetime.now(UTC).isoformat(),
    }


def _write_manifest(target: Path, records: list[dict[str, object]]) -> None:
    """Write a JSON manifest for one source directory."""
    (target / "manifest.json").write_text(
        json.dumps(records, indent=2), encoding="utf-8"
    )


def fetch_cntr(destination: Path | None = None) -> list[dict[str, object]]:
    """Download the CNTR transcriptions archive and extract the earliest witness class."""
    target = destination or raw_dir() / "cntr"
    target.mkdir(parents=True, exist_ok=True)
    archive = target / "transcriptions.tar.gz"
    records = [download_url(CNTR_TARBALL, archive)]
    records[0]["licence"] = CNTR_LICENCE

    extract_dir = target / "transcriptions"
    extract_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        members = []
        for member in tar.getmembers():
            if not member.isfile():
                continue
            parts = member.name.split("/", 1)
            if len(parts) != 2:
                continue
            relative = parts[1]
            if relative.startswith("class 1/") or relative in {"LICENSE.md", "README.md", "MES.g4"}:
                member.name = relative
                members.append(member)
        tar.extractall(extract_dir, members=members, filter="data")

    for path in sorted((extract_dir / "class 1").glob("*.txt")):
        records.append(
            {
                "name": str(path.relative_to(extract_dir)),
                "bytes": path.stat().st_size,
                "sha256": sha256_of(path),
                "licence": CNTR_LICENCE,
                "attribution": CNTR_ATTRIBUTION,
            }
        )
    _write_manifest(target, records)
    return records


def fetch_dss(destination: Path | None = None) -> list[dict[str, object]]:
    """Download the Text-Fabric features needed to read the biblical DSS scrolls."""
    target = destination or raw_dir() / "dss"
    target.mkdir(parents=True, exist_ok=True)
    records = [
        download_url(f"{DSS_BASE}/{name}", target / name) for name in DSS_FILES
    ]
    for record in records:
        record["licence"] = DSS_LICENCE
        record["attribution"] = DSS_ATTRIBUTION
    _write_manifest(target, records)
    return records


def fetch_versification(destination: Path | None = None) -> list[dict[str, object]]:
    """Download the Copenhagen Alliance English and Hebrew versification schemes."""
    target = destination or raw_dir() / "versification"
    target.mkdir(parents=True, exist_ok=True)
    records = [
        download_url(f"{VERSIFICATION_BASE}/{name}", target / name)
        for name in VERSIFICATION_FILES
    ]
    for record in records:
        record["licence"] = VERSIFICATION_LICENCE
        record["attribution"] = VERSIFICATION_ATTRIBUTION
    _write_manifest(target, records)
    return records
