"""Typed state and reducers for the LangGraph driver."""

from __future__ import annotations

import operator
from typing import Annotated, TypedDict

from spirit_study.contracts.definition import Definition
from spirit_study.contracts.finding import Finding
from spirit_study.contracts.verification import Verification

AnalystBatch = tuple[str, list[Finding]]
UsageRecord = dict[str, float | int]


class StudyState(TypedDict):
    """State shared by every node in the study graph."""

    analyst_batches: Annotated[list[AnalystBatch], operator.add]
    findings: list[Finding]
    definition: Definition | None
    verifications: Annotated[list[Verification], operator.add]
    unresolved: list[str]
    analyst_started_at: str | None
    analyst_finished_at: str | None
    synthesis_started_at: str | None
    synthesis_finished_at: str | None
    verification_started_at: str | None
    verification_finished_at: str | None
    usage_by_stage: dict[str, UsageRecord]
    usage_total: UsageRecord


def initial_state() -> StudyState:
    """Return an empty state for a new graph run."""
    return StudyState(
        analyst_batches=[],
        findings=[],
        definition=None,
        verifications=[],
        unresolved=[],
        analyst_started_at=None,
        analyst_finished_at=None,
        synthesis_started_at=None,
        synthesis_finished_at=None,
        verification_started_at=None,
        verification_finished_at=None,
        usage_by_stage={},
        usage_total={},
    )
