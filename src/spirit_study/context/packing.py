"""Deterministic packing of passages under a token budget."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

REF_RE = re.compile(r"^(?P<book>\S+)\s+(?P<chapter>\d+):(?P<verse>\d+)!(?P<word>\d+)$")


@dataclass(frozen=True)
class PassageRef:
    """The minimum information needed to pack a passage."""

    passage_id: str
    token_count: int
    corpus: str
    book: str
    start_ref: str
    end_ref: str


def ref_key(reference: str) -> tuple[int, int, int]:
    """Return a sortable key for a Macula reference."""
    match = REF_RE.match(reference)
    if match is None:
        return (0, 0, 0)
    return (
        int(match.group("chapter")),
        int(match.group("verse")),
        int(match.group("word")),
    )


def pack_refs(refs: Sequence[PassageRef], token_budget: int) -> list[list[PassageRef]]:
    """Pack passages greedily in deterministic order, respecting the budget."""
    if token_budget <= 0:
        raise ValueError("token_budget must be positive")
    ordered = sorted(
        refs,
        key=lambda item: (item.corpus, item.book, *ref_key(item.start_ref), item.passage_id),
    )
    packs: list[list[PassageRef]] = []
    current: list[PassageRef] = []
    total = 0
    for item in ordered:
        if current and total + item.token_count > token_budget:
            packs.append(current)
            current = []
            total = 0
        current.append(item)
        total += item.token_count
    if current:
        packs.append(current)
    return packs


def pack_passages(
    connection: sqlite3.Connection,
    token_budget: int = 20_000,
) -> list[list[PassageRef]]:
    """Load passages from the corpus and pack them."""
    rows = connection.execute(
        """
        SELECT p.id, p.token_count, p.corpus, p.book, p.start_ref, p.end_ref
        FROM passage p
        JOIN occurrence_passage op ON op.passage_id = p.id
        GROUP BY p.id
        """
    ).fetchall()
    refs = [
        PassageRef(
            passage_id=row["id"],
            token_count=row["token_count"],
            corpus=row["corpus"],
            book=row["book"],
            start_ref=row["start_ref"],
            end_ref=row["end_ref"],
        )
        for row in rows
    ]
    return pack_refs(refs, token_budget)


def pack_summary(connection: sqlite3.Connection, token_budget: int = 20_000) -> dict[str, int]:
    """Return pack counts and token statistics."""
    packs = pack_passages(connection, token_budget)
    sizes = [sum(item.token_count for item in pack) for pack in packs]
    return {
        "packs": len(packs),
        "passages": sum(len(pack) for pack in packs),
        "tokens": sum(sizes),
        "largest_pack": max(sizes) if sizes else 0,
    }
