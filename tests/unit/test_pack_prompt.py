from __future__ import annotations

import json

from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack
from spirit_study.pipeline.pack_prompt import (
    occurrence_for_prompt,
    pack_for_prompt,
    pack_json,
    passage_for_prompt,
)


def make_pack() -> Pack:
    """Build one pack with a single occurrence and passage."""
    occurrence = Occurrence(
        occ_id="occ-1",
        lexeme_key="pneuma",
        strong_base="G4151",
        editor_sense_hint="G",
        text_type="NKO",
        book_osis="Jhn",
        chapter=3,
        verse=8,
        word_index=1,
        ref_eng="Jhn.3.8",
        surface="πνεῦμα",
        normalized="πνευμα",
        transliteration="pneuma",
        gloss="spirit",
        morphology="N-NSN",
        corpus_section="Gospels",
        source_file="TAGNT",
        source_line=1,
    )
    passage = Passage(
        passage_id="passage-1",
        corpus="greek_nt",
        book_osis="Jhn",
        start_ref="JHN 3:8!1",
        end_ref="JHN 3:8!5",
        clause_ids=["greek_nt:c1"],
        context_source="macula",
        text="τὸ πνεῦμα ὅπου θέλει πνεῖ",
        token_count=5,
        occurrence_ids=[occurrence.occ_id],
    )
    return Pack(
        pack_id="pack-001",
        token_count=5,
        passages=[passage],
        occurrences=[occurrence],
    )


def test_pack_payload_keeps_only_analyst_fields() -> None:
    payload = pack_for_prompt(make_pack())

    assert set(payload) == {"pack_id", "passages", "occurrences"}
    assert set(payload["passages"][0]) == {
        "passage_id",
        "corpus",
        "ref",
        "text",
        "occurrence_ids",
    }
    assert set(payload["occurrences"][0]) == {
        "occ_id",
        "ref",
        "surface",
        "transliteration",
        "gloss",
        "morphology",
        "strong_base",
        "editor_sense_hint",
        "corpus_section",
    }


def test_compact_payload_is_smaller_and_deterministic() -> None:
    pack = make_pack()
    compact = pack_json(pack)
    full = json.dumps(pack.model_dump(mode="json"), sort_keys=True)

    assert compact == pack_json(make_pack())
    assert len(compact) < len(full)
    assert "source_file" not in compact
    assert "source_line" not in compact
    assert "clause_ids" not in compact
    assert "passage-1" in compact
    assert "τὸ πνεῦμα ὅπου θέλει πνεῖ" in compact


def test_passage_and_occurrence_helpers_are_stable() -> None:
    pack = make_pack()

    assert passage_for_prompt(pack.passages[0])["ref"] == "JHN 3:8!1 -> JHN 3:8!5"
    assert occurrence_for_prompt(pack.occurrences[0])["ref"] == "Jhn.3.8"
