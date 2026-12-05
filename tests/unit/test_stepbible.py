from __future__ import annotations

import pytest

from spirit_study.ingest.stepbible.dstrong import root_index, root_token, split_strong
from spirit_study.ingest.stepbible.model import ParsedToken
from spirit_study.ingest.stepbible.reader import iter_records
from spirit_study.ingest.stepbible.tagnt import parse_editions, parse_tagnt, parse_variant
from spirit_study.ingest.stepbible.tahot import parse_tahot
from spirit_study.text.refs import parse_record_id


def tahot_line(fields: list[str]) -> str:
    """Build a TAHOT line padded to the expected column count."""
    padded = fields + [""] * (16 - len(fields))
    return "\t".join(padded)


def test_root_token_prefers_braced_root() -> None:
    assert root_token("H9005/{H7307H}") == "H7307H"
    assert root_token("{H7307G}/H9020") == "H7307G"
    assert root_token("H9003/{H7225G}") == "H7225G"


def test_split_strong() -> None:
    assert split_strong("H7307G") == ("H7307", "G")
    assert split_strong("H7307") == ("H7307", None)
    assert split_strong("G4151_A") == ("G4151", None)


def test_root_index_aligns_segments() -> None:
    assert root_index(["H9005", "{H7307H}"], "H7307H") == 1
    assert root_index(["{H7307G}", "H9020"], "H7307G") == 0


def test_record_id_parses_dual_versification() -> None:
    record = parse_record_id("Dan.4.8(4.5)#12=L")
    assert record is not None
    assert (record.book, record.chapter, record.verse, record.word) == ("Dan", 4, 8, 12)
    assert record.alt_verse == "4.5"


def test_record_id_rejects_interlinear_lines() -> None:
    assert parse_record_id("#_Word+Grammar") is None


def test_tahot_extracts_root_surface_and_lemma() -> None:
    line = tahot_line(
        [
            "Gen.3.8#08=L",
            "לְ/ר֣וּחַ",
            "le./Ru.ach",
            "to/ [the] wind of",
            "H9005/{H7307H}",
            "HR/Ncfsc",
            "",
            "",
            "H7307H",
            "",
            "",
            "H9005=ל=to/{H7307H=רוּחַ=: breath»spirit:2_breath;_wind}",
        ]
    )
    record = parse_record_id(line.split("\t", 1)[0])
    assert record is not None
    token = parse_tahot(line, record, "fixture.txt", 1)
    assert isinstance(token, ParsedToken)
    assert token.strong_base == "H7307"
    assert token.strong_disambig == "H"
    assert token.surface == "ר֣וּחַ"
    assert token.normalized == "רוח"
    assert token.lemma == "רוּחַ"
    assert token.morphology == "Ncfsc"


def test_tagnt_extracts_surface_and_editions() -> None:
    line = "\t".join(
        [
            "Mat.3.11#28=NKO",
            "πνεύματι (pneumati)",
            "[the] Spirit",
            "G4151G=N-DSN",
            "πνεῦμα=spirit/breath",
            "NA28+NA27+Tyn+SBL+WH+Treg+TR+Byz",
            "",
            "",
            "",
            "",
            "#28",
            "G4151",
        ]
    )
    record = parse_record_id(line.split("\t", 1)[0])
    assert record is not None
    token = parse_tagnt(line, record, "fixture.txt", 1)
    assert token is not None
    assert token.strong_base == "G4151"
    assert token.strong_disambig == "G"
    assert token.surface == "πνεύματι"
    assert token.transliteration == "pneumati"
    assert token.lemma == "πνεῦμα"
    assert token.morphology == "N-DSN"


def test_parse_editions_keeps_displacement() -> None:
    editions = parse_editions("NA28+TR»2+Byz«4")
    assert ("TR", "»2") in editions
    assert ("Byz", "«4") in editions
    assert ("NA28", None) in editions


def test_variant_column_is_parsed() -> None:
    line = "\t".join(
        [
            "Act.18.5#15=N(K)O",
            "λόγῳ (logō)",
            "word",
            "G3056=N-DSM",
            "λόγος=word",
            "NA28+NA27+Tyn+SBL+WH+Treg",
            "πνεύματι (T=pneumati) spirit - G4151=N-DSN in: TR+Byz",
        ]
    )
    record = parse_record_id(line.split("\t", 1)[0])
    assert record is not None
    variant = parse_variant(record, line)
    assert variant is not None
    assert variant.strong_base == "G4151"
    assert variant.editions == "TR+Byz"


@pytest.mark.parametrize(
    "head",
    ["Gen.1.1#01=L", "Dan.4.8(4.5)#12=L", "Mat.1.1#01=NKO", "Psa.3.0#01=L"],
)
def test_record_ids_are_valid(head: str) -> None:
    assert parse_record_id(head) is not None


def test_iter_records_skips_header_lines(tmp_path) -> None:
    path = tmp_path / "fixture.txt"
    path.write_text(
        "header line\t\n" "#_Word+Grammar\tH9002\n" "Gen.1.1#01=L\tבְּרֵאשִׁית\n",
        encoding="utf-8",
    )
    records = list(iter_records(path))
    assert len(records) == 1
    assert records[0][2].ref == "Gen.1.1"
