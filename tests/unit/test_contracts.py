from __future__ import annotations

import pytest
from pydantic import ValidationError

from spirit_study.contracts import EvidenceRef, Finding, LexemeRef, LexemeSpec


def test_finding_requires_evidence() -> None:
    with pytest.raises(ValidationError):
        Finding(
            finding_id="f1",
            analyst="lexical",
            claim="ruach means wind",
            evidence=[],
            confidence="high",
            method="llm-interpretation",
        )


def test_finding_accepts_valid_evidence() -> None:
    finding = Finding(
        finding_id="f1",
        analyst="lexical",
        claim="ruach is used of wind in Gen 8:1",
        evidence=[EvidenceRef(kind="occurrence", ref="Gen.8.1#12")],
        confidence="high",
        method="hybrid",
    )
    assert finding.evidence[0].ref == "Gen.8.1#12"


def test_spec_rejects_empty_lexemes() -> None:
    with pytest.raises(ValidationError):
        LexemeSpec(
            spec_id="spirit",
            question="How is spirit used?",
            lexemes=[],
            corpora=["hebrew_ot"],
        )


def test_spec_accepts_a_lexeme() -> None:
    spec = LexemeSpec(
        spec_id="spirit",
        question="How is spirit used?",
        lexemes=[
            LexemeRef(
                key="ruach-he",
                lang="he",
                strong_base="H7307",
                lemma_pointed="רוּחַ",
                lemma_normalized="רוח",
                transliteration="ruach",
                glosses=["spirit", "wind", "breath"],
                rationale="primary Hebrew lexeme",
            )
        ],
        corpora=["hebrew_ot"],
    )
    assert spec.sense_policy == "include_all"
