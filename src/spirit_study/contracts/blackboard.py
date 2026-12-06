"""Blackboard contracts and the store protocol every driver sees."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from spirit_study.contracts.finding import EvidenceRef

EntryKind = Literal["question", "finding", "consultation", "decision"]
EntryStatus = Literal["open", "investigating", "resolved", "abandoned"]


class Question(BaseModel):
    """A question raised by an analyst for consultation."""

    model_config = ConfigDict(frozen=True)

    question_id: str
    complexity: Literal["low", "medium", "high"]
    why_it_matters: str
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"
    disagreement: bool = False


class BlackboardEntry(BaseModel):
    """One immutable state of a blackboard record."""

    model_config = ConfigDict(frozen=True)

    entry_id: str
    run_id: str
    kind: EntryKind
    status: EntryStatus
    owner: str | None = None
    lease_expires_at: datetime | None = None
    parent_id: str | None = None
    author_agent: str
    model_profile: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class BlackboardProtocol(Protocol):
    """The blackboard operations drivers may use."""

    def add(
        self,
        entry_id: str,
        kind: EntryKind,
        author_agent: str,
        payload: dict[str, Any],
        *,
        parent_id: str | None = None,
        model_profile: str | None = None,
    ) -> BlackboardEntry:
        """Append one entry and return it."""
        ...

    def get(self, entry_id: str) -> BlackboardEntry | None:
        """Return one entry by ID."""
        ...

    def entries(
        self,
        *,
        kind: EntryKind | None = None,
        status: EntryStatus | None = None,
        parent_id: str | None = None,
    ) -> list[BlackboardEntry]:
        """Return matching entries in creation order."""
        ...

    def claim(self, entry_id: str, owner: str, ttl_seconds: int) -> bool:
        """Lease an open entry to one owner."""
        ...

    def release(self, entry_id: str) -> BlackboardEntry:
        """Return a claimed entry to ``open``."""
        ...

    def resolve(self, entry_id: str, payload: dict[str, Any]) -> BlackboardEntry:
        """Resolve an entry and merge its payload."""
        ...

    def abandon(self, entry_id: str, reason: str) -> BlackboardEntry:
        """Mark an entry abandoned with a reason."""
        ...

    def expire_leases(self) -> int:
        """Return expired leases to ``open`` and report how many changed."""
        ...
