from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from spirit_study.pipeline import prepare
from spirit_study.pipeline.prepare import (
    default_spec,
    load_run,
    prepare_run,
    resolve_run_dir,
    spec_hash,
)

SCHEMA = """
CREATE TABLE token (
    id INTEGER PRIMARY KEY,
    corpus TEXT, text_type TEXT, book TEXT, chapter INTEGER, verse INTEGER,
    word INTEGER, ref TEXT, ref_alt TEXT, ref_org TEXT, surface TEXT,
    normalized TEXT, transliteration TEXT, gloss TEXT, strong_base TEXT,
    strong_disambig TEXT, lemma TEXT, morphology TEXT, corpus_section TEXT,
    source_file TEXT, source_line INTEGER, occ_key TEXT UNIQUE
);
CREATE TABLE passage (
    id TEXT PRIMARY KEY, corpus TEXT, book TEXT, start_ref TEXT, end_ref TEXT,
    clause_ids TEXT, context_source TEXT, token_count INTEGER, text TEXT,
    first_rowid INTEGER, last_rowid INTEGER
);
CREATE TABLE occurrence_passage (
    occ_key TEXT PRIMARY KEY, passage_id TEXT
);
"""


def make_connection() -> sqlite3.Connection:
    """Create a minimal corpus with one focus occurrence and one passage."""
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    connection.execute(
        """
        INSERT INTO token
            (id, corpus, text_type, book, chapter, verse, word, ref, ref_alt,
             ref_org, surface, normalized, transliteration, gloss, strong_base,
             strong_disambig, lemma, morphology, corpus_section, source_file,
             source_line, occ_key)
        VALUES (1, 'greek_nt', 'NKO', 'Jhn', 3, 8, 1, 'Jhn.3.8', NULL,
                'Jhn.3.8', 'πνεῦμα', 'πνευμα', 'pneuma', 'spirit', 'G4151',
                'G', NULL, NULL, 'Gospels', 'TAGNT', 1,
                'greek_nt:Jhn.3.8#01:NKO')
        """
    )
    connection.execute(
        """
        INSERT INTO passage
            (id, corpus, book, start_ref, end_ref, clause_ids, context_source,
             token_count, text, first_rowid, last_rowid)
        VALUES ('passage-1', 'greek_nt', 'Jhn', 'JHN 3:8!1', 'JHN 3:8!5',
                '[]', 'macula', 5, 'τὸ πνεῦμα ὅπου θέλει πνεῖ', 1, 5)
        """
    )
    connection.execute(
        "INSERT INTO occurrence_passage (occ_key, passage_id) "
        "VALUES ('greek_nt:Jhn.3.8#01:NKO', 'passage-1')"
    )
    return connection


def test_resolve_run_dir_accepts_project_relative_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "project"
    run_dir = project / "runs" / "demo"
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text("{}", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.setattr(prepare, "project_root", lambda: project)
    monkeypatch.setattr(prepare, "runs_dir", lambda: project / "runs")
    monkeypatch.chdir(elsewhere)

    assert resolve_run_dir("runs/demo") == run_dir
    assert resolve_run_dir("demo") == run_dir
    assert resolve_run_dir(run_dir) == run_dir
    assert resolve_run_dir("runs/missing") == project / "runs" / "missing"


def test_spec_hash_excludes_approval_metadata() -> None:
    first = default_spec(approved=True)
    second = default_spec(approved=True)
    assert spec_hash(first) == spec_hash(second)


def test_prepare_run_writes_frozen_files(tmp_path: Path) -> None:
    spec = default_spec(approved=True)
    manifest = prepare_run(make_connection(), tmp_path / "run-1", spec, token_budget=1000)
    assert manifest.run_id == "run-1"
    assert manifest.occurrence_count == 1
    assert len(manifest.packs) == 1
    assert (tmp_path / "run-1" / "run.json").exists()
    assert (tmp_path / "run-1" / "packs.json").exists()
    assert (tmp_path / "run-1" / "blackboard.sqlite").exists()
    assert (tmp_path / "run-1" / "prompts" / "analyst.md").exists()
    assert (tmp_path / "run-1" / "prompts" / "rendered" / "analyst_pack-001.txt").exists()
    assert len(manifest.prompts) == 5
    assert manifest.spec.content_hash == spec_hash(manifest.spec)


def test_prepare_run_renders_a_compact_prompt(tmp_path: Path) -> None:
    spec = default_spec(approved=True)
    manifest = prepare_run(
        make_connection(), tmp_path / "run-1", spec, token_budget=1000
    )

    prompt_path = (
        tmp_path
        / "run-1"
        / "prompts"
        / "rendered"
        / "analyst_pack-001.txt"
    )
    text = prompt_path.read_text(encoding="utf-8")

    assert manifest.packs[0].prompt_chars > 0
    assert "τὸ πνεῦμα ὅπου θέλει πνεῖ" in text
    assert "source_file" not in text
    assert "source_line" not in text
    assert "clause_ids" not in text


def test_load_run_checks_hashes(tmp_path: Path) -> None:
    spec = default_spec(approved=True)
    prepare_run(make_connection(), tmp_path / "run-1", spec, token_budget=1000)
    manifest, packs = load_run(tmp_path / "run-1")
    assert manifest.run_id == "run-1"
    assert len(packs) == 1
    assert packs[0].pack_id == "pack-001"
    (tmp_path / "run-1" / "packs.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="packs.json hash"):
        load_run(tmp_path / "run-1")


def test_unapproved_spec_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not been approved"):
        prepare_run(
            make_connection(),
            tmp_path / "run-1",
            default_spec(approved=False),
            token_budget=1000,
        )
