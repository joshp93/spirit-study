"""Typed artefacts shared by every driver."""

from spirit_study.contracts.analyst import AnalystInput, AnalystOutput
from spirit_study.contracts.blackboard import (
    BlackboardEntry,
    BlackboardProtocol,
    EntryKind,
    EntryStatus,
    Question,
)
from spirit_study.contracts.consultation import (
    Consultation,
    PanelRequest,
    PanelResult,
)
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.driver import DriverContext, StudyDriver
from spirit_study.contracts.finding import EvidenceRef, Finding
from spirit_study.contracts.lexeme import ExcludedNeighbour, LexemeRef, LexemeSpec
from spirit_study.contracts.llm import LLMClient, LLMMessage, LLMRequest, LLMResponse
from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.prompts import PromptSource, RenderedPrompt
from spirit_study.contracts.reading import Coverage, Reading
from spirit_study.contracts.result import StageRecord, StudyResult, Usage
from spirit_study.contracts.run import Pack, PackSummary, PromptRecord, RunManifest
from spirit_study.contracts.verification import CitationCheck, ClaimCheck, Verification

__all__ = [
    "AnalystInput",
    "AnalystOutput",
    "BlackboardEntry",
    "BlackboardProtocol",
    "CitationCheck",
    "ClaimCheck",
    "Consultation",
    "Coverage",
    "Definition",
    "DriverContext",
    "EntryKind",
    "EntryStatus",
    "EvidenceRef",
    "ExcludedNeighbour",
    "Finding",
    "LLMClient",
    "LLMMessage",
    "LLMRequest",
    "LLMResponse",
    "LexemeRef",
    "LexemeSpec",
    "Occurrence",
    "Pack",
    "PanelRequest",
    "PanelResult",
    "PackSummary",
    "Passage",
    "PromptRecord",
    "PromptSource",
    "Question",
    "Reading",
    "RenderedPrompt",
    "RunManifest",
    "StageRecord",
    "StudyDriver",
    "StudyResult",
    "Usage",
    "Verification",
]
