"""Clause-unit segmentation for context expansion.

A unit is a maximal run of consecutive Macula tokens that share the same
innermost clause. Units therefore partition the text at clause boundaries
without overlapping, which is what makes clause-level expansion possible for
Hebrew as well as Greek.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class Unit:
    """A non-overlapping run of tokens sharing one innermost clause."""

    id: str
    corpus: str
    book: str
    chapter: int
    sentence_id: str
    clause_id: str | None
    token_count: int
    first_rowid: int
    last_rowid: int
    start_ref: str
    end_ref: str


@dataclass(frozen=True)
class UnitIndex:
    """Ordered units for one corpus, with lookup by token rowid."""

    units: list[Unit]
    by_rowid: dict[int, int]


@dataclass(frozen=True)
class UnitWindowConfig:
    """Token bounds for clause-unit expansion."""

    min_tokens: int = 120
    max_tokens: int = 600


def load_units(connection: sqlite3.Connection, corpus: str) -> UnitIndex:
    """Load and group every Macula token for a corpus into clause units."""
    rows = connection.execute(
        """
        SELECT rowid, sentence_id, clause_id, chapter, ref, surface
        FROM macula_token
        WHERE corpus = ?
        ORDER BY rowid
        """,
        (corpus,),
    ).fetchall()

    units: list[Unit] = []
    by_rowid: dict[int, int] = {}
    group: list[sqlite3.Row] = []
    current_key: tuple[str, str | None] | None = None

    def flush() -> None:
        if not group:
            return
        first, last = group[0], group[-1]
        index = len(units)
        unit = Unit(
            id=f"{corpus}:u{first['rowid']}",
            corpus=corpus,
            book=first["ref"].split()[0].title(),
            chapter=first["chapter"],
            sentence_id=first["sentence_id"],
            clause_id=first["clause_id"],
            token_count=len(group),
            first_rowid=first["rowid"],
            last_rowid=last["rowid"],
            start_ref=first["ref"],
            end_ref=last["ref"],
        )
        units.append(unit)
        for item in group:
            by_rowid[item["rowid"]] = index

    for row in rows:
        key = (row["sentence_id"], row["clause_id"])
        if key != current_key:
            flush()
            group = []
            current_key = key
        group.append(row)
    flush()
    return UnitIndex(units=units, by_rowid=by_rowid)


def expand_units(
    index: UnitIndex,
    rowid: int,
    config: UnitWindowConfig,
) -> list[Unit]:
    """Expand outward from the unit containing ``rowid`` until the token floor is met."""
    start = index.by_rowid.get(rowid)
    if start is None:
        return []
    focus = index.units[start]
    selected = {start}
    total = focus.token_count
    left, right = start - 1, start + 1
    left_total = right_total = 0

    while total < config.min_tokens:
        options: dict[str, int] = {}
        if left >= 0:
            candidate = index.units[left]
            if candidate.book == focus.book and abs(candidate.chapter - focus.chapter) <= 1:
                options["left"] = left
        if right < len(index.units):
            candidate = index.units[right]
            if candidate.book == focus.book and abs(candidate.chapter - focus.chapter) <= 1:
                options["right"] = right
        if not options:
            break
        order = list(options)
        if len(order) == 2 and right_total < left_total:
            order = ["right", "left"]
        chosen_side = next(
            (
                side
                for side in order
                if total + index.units[options[side]].token_count <= config.max_tokens
            ),
            None,
        )
        if chosen_side is None:
            break
        chosen = options[chosen_side]
        selected.add(chosen)
        total += index.units[chosen].token_count
        if chosen_side == "left":
            left_total += index.units[chosen].token_count
            left -= 1
        else:
            right_total += index.units[chosen].token_count
            right += 1

    while total > config.max_tokens and len(selected) > 1:
        farthest = max(selected, key=lambda item: abs(item - start))
        selected.remove(farthest)
        total -= index.units[farthest].token_count

    return [index.units[item] for item in sorted(selected)]
