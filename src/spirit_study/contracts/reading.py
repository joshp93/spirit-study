"""Witness reading and coverage contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Reading(BaseModel):
    """One witness's reading at a focus occurrence."""

    model_config = ConfigDict(frozen=True)

    reading_id: str
    witness_id: str
    occurrence_id: str
    status: Literal["agrees", "variant", "absent", "unknown"]
    surface: str | None = None
    normalized: str | None = None
    confidence: float = Field(ge=0, le=1)
    method: Literal[
        "aligned", "gap", "absent", "lacuna", "excluded", "not_covered"
    ]
    notes: str | None = None


class Coverage(BaseModel):
    """A witness's verse coverage for one chapter."""

    model_config = ConfigDict(frozen=True)

    witness_id: str
    book_osis: str
    chapter: int
    verses_present: int = 0
    verses_lacunose: int = 0
    verses_absent: int = 0
    verses_total: int = 0
