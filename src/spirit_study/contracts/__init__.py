"""Typed artefacts shared by every driver."""

from spirit_study.contracts.consultation import Consultation
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.driver import DriverContext, StudyDriver
from spirit_study.contracts.finding import EvidenceRef, Finding
from spirit_study.contracts.lexeme import ExcludedNeighbour, LexemeRef, LexemeSpec
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.result import StageRecord, StudyResult, Usage
from spirit_study.contracts.verification import CitationCheck, ClaimCheck, Verification

__all__ = [
    "CitationCheck",
    "ClaimCheck",
    "Consultation",
    "Definition",
    "DriverContext",
    "EvidenceRef",
    "ExcludedNeighbour",
    "Finding",
    "LexemeRef",
    "LexemeSpec",
    "Occurrence",
    "Passage",
    "StageRecord",
    "StudyDriver",
    "StudyResult",
    "Usage",
    "Verification",
]
