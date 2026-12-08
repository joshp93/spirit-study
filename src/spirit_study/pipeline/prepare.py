"""Build a frozen run directory: spec, packs, prompts and an empty blackboard."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from spirit_study.blackboard.store import Blackboard
from spirit_study.config.paths import project_root, runs_dir
from spirit_study.context.packing import pack_passages
from spirit_study.contracts.lexeme import ExcludedNeighbour, LexemeRef, LexemeSpec
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import (
    Pack,
    PackSummary,
    PromptRecord,
    RunManifest,
)
from spirit_study.pipeline.pack_prompt import pack_json
from spirit_study.pipeline.prompts import PromptRegistry
from spirit_study.pipeline.stages import ANALYST_INSTRUCTIONS

LEXEME_KEYS = {
    "H7307": "ruach_he",
    "H7308": "ruach_arc",
    "G4151": "pneuma",
}


def default_spec(*, approved: bool = False) -> LexemeSpec:
    """Return the project's default lexeme specification."""
    return LexemeSpec(
        spec_id="spirit-v1",
        question=(
            "What usage clusters emerge from the texts themselves, and is there an "
            "emergent biblical definition of the lexeme behind 'spirit'?"
        ),
        lexemes=[
            LexemeRef(
                key="ruach_he",
                lang="he",
                strong_base="H7307",
                lemma_pointed="רוּחַ",
                lemma_normalized="רוח",
                transliteration="ruach",
                glosses=["spirit", "breath", "wind"],
                rationale="The Hebrew lexeme behind the English word 'spirit'.",
            ),
            LexemeRef(
                key="ruach_arc",
                lang="arc",
                strong_base="H7308",
                lemma_pointed="רוּחַ",
                lemma_normalized="רוח",
                transliteration="ruach",
                glosses=["spirit"],
                rationale="The Aramaic cognate in Daniel and Ezra; kept separate.",
            ),
            LexemeRef(
                key="pneuma",
                lang="grc",
                strong_base="G4151",
                lemma_pointed="πνεῦμα",
                lemma_normalized="πνευμα",
                transliteration="pneuma",
                glosses=["spirit", "breath", "wind"],
                rationale="The Greek lexeme behind the English word 'spirit'.",
            ),
        ],
        excluded=[
            ExcludedNeighbour(
                strong="H5397",
                lemma_normalized="נשמה",
                gloss="breath, life-breath",
                overlap_risk="high",
                why="A near-neighbour for 'breath' but a different lexeme.",
            ),
            ExcludedNeighbour(
                strong="H5315",
                lemma_normalized="נפש",
                gloss="soul, life",
                overlap_risk="medium",
                why="Overlaps with 'spirit' in translation but is a distinct lexeme.",
            ),
            ExcludedNeighbour(
                strong="G4154",
                lemma_normalized="πνεω",
                gloss="to blow, to breathe",
                overlap_risk="high",
                why="The verb behind πνεῦμα; excluded to keep the noun population clean.",
            ),
            ExcludedNeighbour(
                strong="G5590",
                lemma_normalized="ψυχη",
                gloss="soul, life",
                overlap_risk="medium",
                why="Frequently translated alongside 'spirit' but is a different lexeme.",
            ),
        ],
        corpora=["hebrew_ot", "aramaic_ot", "greek_nt"],
        scope_decisions=[
            "Select on the Strong's base number, never the editorial sense letter.",
            "Aramaic H7308 is labelled separately from Hebrew H7307.",
            "Non-biblical corpora are out of scope for this pass.",
        ],
        approved_by_human=approved,
        approved_at=datetime.now(UTC) if approved else None,
    )


def canonical_json(value: object) -> str:
    """Return a stable JSON representation for hashing."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def content_hash(value: object) -> str:
    """Return the SHA-256 hex digest of a canonical JSON value."""
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def spec_hash(spec: LexemeSpec) -> str:
    """Return a hash over the scope content, excluding approval metadata."""
    payload = spec.model_dump(
        mode="json",
        exclude={"content_hash", "approved_by_human", "approved_at"},
    )
    return content_hash(payload)


def approve(spec: LexemeSpec) -> LexemeSpec:
    """Return an approved copy of a specification."""
    return spec.model_copy(
        update={
            "approved_by_human": True,
            "approved_at": datetime.now(UTC),
        }
    )


def load_focus_occurrences(connection: sqlite3.Connection) -> list[Occurrence]:
    """Return every focus occurrence as a contract."""
    rows = connection.execute(
        """
        SELECT occ_key, text_type, book, chapter, verse, word, ref, surface,
               normalized, transliteration, gloss, morphology, strong_base,
               strong_disambig, corpus_section, source_file, source_line
        FROM token
        WHERE (corpus = 'hebrew_ot' AND strong_base IN ('H7307', 'H7308'))
           OR (corpus = 'greek_nt' AND strong_base = 'G4151')
        ORDER BY corpus, ref_org, word, id
        """
    ).fetchall()
    return [
        Occurrence(
            occ_id=row["occ_key"],
            lexeme_key=LEXEME_KEYS[row["strong_base"]],
            strong_base=row["strong_base"],
            editor_sense_hint=row["strong_disambig"],
            text_type=row["text_type"],
            book_osis=row["book"],
            chapter=row["chapter"],
            verse=row["verse"],
            word_index=row["word"],
            ref_eng=row["ref"],
            surface=row["surface"],
            normalized=row["normalized"],
            transliteration=row["transliteration"],
            gloss=row["gloss"],
            morphology=row["morphology"],
            corpus_section=row["corpus_section"],
            source_file=row["source_file"],
            source_line=row["source_line"],
        )
        for row in rows
    ]


def load_passages(
    connection: sqlite3.Connection,
    occurrences: dict[str, Occurrence],
) -> dict[str, Passage]:
    """Return every stored passage with its occurrence IDs."""
    passages: dict[str, Passage] = {}
    for row in connection.execute(
        """
        SELECT id, corpus, book, start_ref, end_ref, clause_ids, context_source,
               token_count, text, first_rowid, last_rowid
        FROM passage ORDER BY id
        """
    ):
        occurrence_ids = [
            item["occ_key"]
            for item in connection.execute(
                """
                SELECT occ_key FROM occurrence_passage
                WHERE passage_id = ? ORDER BY occ_key
                """,
                (row["id"],),
            )
            if item["occ_key"] in occurrences
        ]
        span = None
        if row["first_rowid"] is not None and row["last_rowid"] is not None:
            span = (int(row["first_rowid"]), int(row["last_rowid"]))
        passages[row["id"]] = Passage(
            passage_id=row["id"],
            corpus=row["corpus"],
            book_osis=row["book"],
            start_ref=row["start_ref"],
            end_ref=row["end_ref"],
            clause_ids=json.loads(row["clause_ids"]),
            context_source=row["context_source"],
            text=row["text"],
            token_span=span,
            token_count=int(row["token_count"]),
            occurrence_ids=occurrence_ids,
        )
    return passages


def build_packs(
    connection: sqlite3.Connection,
    token_budget: int = 20_000,
) -> list[Pack]:
    """Build deterministic packs from the stored passages."""
    occurrences = {item.occ_id: item for item in load_focus_occurrences(connection)}
    passages = load_passages(connection, occurrences)
    groups = pack_passages(connection, token_budget)
    packs: list[Pack] = []
    for index, group in enumerate(groups, start=1):
        pack_passages_list = [passages[ref.passage_id] for ref in group]
        occurrence_ids = sorted(
            {
                occurrence_id
                for passage in pack_passages_list
                for occurrence_id in passage.occurrence_ids
            }
        )
        packs.append(
            Pack(
                pack_id=f"pack-{index:03d}",
                token_count=sum(ref.token_count for ref in group),
                passages=pack_passages_list,
                occurrences=[occurrences[occurrence_id] for occurrence_id in occurrence_ids],
            )
        )
    return packs


def prepare_run(
    connection: sqlite3.Connection,
    out_dir: Path,
    spec: LexemeSpec,
    *,
    token_budget: int = 20_000,
    seed: int = 0,
) -> RunManifest:
    """Write the frozen run directory and return its manifest."""
    if not spec.approved_by_human:
        raise ValueError("spec has not been approved by a human")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    resolved_spec = spec.model_copy(update={"content_hash": spec_hash(spec)})
    packs = build_packs(connection, token_budget)

    packs_path = out_dir / "packs.json"
    packs_path.write_text(
        json.dumps([pack.model_dump(mode="json") for pack in packs], indent=2, sort_keys=True),
        encoding="utf-8",
    )
    packs_hash = hashlib.sha256(packs_path.read_bytes()).hexdigest()

    registry = PromptRegistry()
    prompt_records = registry.copy_to(out_dir / "prompts")
    rendered_dir = out_dir / "prompts" / "rendered"
    rendered_dir.mkdir(parents=True, exist_ok=True)
    for pack in packs:
        pack_payload = pack_json(pack)
        rendered = registry.render(
            "analyst",
            {
                "question": resolved_spec.question,
                "spec_json": resolved_spec.model_dump_json(indent=2),
                "pack_id": pack.pack_id,
                "pack_json": pack_payload,
                "instructions": ANALYST_INSTRUCTIONS,
            },
        )
        path = rendered_dir / f"analyst_{pack.pack_id}.txt"
        path.write_text(rendered.text, encoding="utf-8")
        prompt_records.append(
            PromptRecord(
                name=f"analyst:{pack.pack_id}",
                version=rendered.version,
                template_hash=registry.template_hash("analyst"),
                rendered_hash=rendered.content_hash,
                path=str(path.relative_to(out_dir)),
            )
        )

    Blackboard(out_dir / "blackboard.sqlite", run_id=out_dir.name).close()

    manifest = RunManifest(
        run_id=out_dir.name,
        created_at=datetime.now(UTC),
        spec=resolved_spec,
        spec_hash=spec_hash(resolved_spec),
        packs_hash=packs_hash,
        packs=[
            PackSummary(
                pack_id=pack.pack_id,
                token_count=pack.token_count,
                passage_count=len(pack.passages),
                occurrence_count=len(pack.occurrences),
                prompt_chars=len(pack_json(pack)),
            )
            for pack in packs
        ],
        prompts=prompt_records,
        occurrence_count=len({item.occ_id for pack in packs for item in pack.occurrences}),
        seed=seed,
    )
    (out_dir / "run.json").write_text(
        manifest.model_dump_json(indent=2), encoding="utf-8"
    )
    return manifest


def resolve_run_dir(value: str | Path) -> Path:
    """Resolve a run ID or path to a run directory.

    Relative paths are tried against the working directory first, then the
    project root. A bare run ID resolves below the project's ``runs/``
    directory.
    """
    path = Path(value)
    if path.exists():
        return path
    project_path = project_root() / path
    if project_path.exists():
        return project_path
    if path.parts and path.parts[0] == runs_dir().name:
        return runs_dir().joinpath(*path.parts[1:])
    return runs_dir() / str(value)


def load_run(run_dir: Path) -> tuple[RunManifest, list[Pack]]:
    """Load and integrity-check a prepared run directory."""
    run_dir = Path(run_dir)
    manifest = RunManifest.model_validate_json(
        (run_dir / "run.json").read_text(encoding="utf-8")
    )
    packs_bytes = (run_dir / "packs.json").read_bytes()
    if hashlib.sha256(packs_bytes).hexdigest() != manifest.packs_hash:
        raise ValueError("packs.json hash does not match run.json")
    if spec_hash(manifest.spec) != manifest.spec_hash:
        raise ValueError("spec hash does not match run.json")
    packs = [
        Pack.model_validate(item)
        for item in json.loads(packs_bytes.decode("utf-8"))
    ]
    return manifest, packs
