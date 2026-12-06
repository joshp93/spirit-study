"""Sequence alignment between STEPBible tokens and Macula tokens."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

MATCH_SCORE = 2
GAP_SCORE = -1
MAX_CONCAT = 3


@dataclass(frozen=True)
class Alignment:
    """A mapping from STEPBible token positions to Macula token positions."""

    mapping: dict[int, int]
    matches: int
    total: int

    @property
    def confidence(self) -> float:
        """Return the fraction of STEPBible tokens that found a Macula counterpart."""
        return self.matches / self.total if self.total else 0.0


def align_verse(step: Sequence[str], macula: Sequence[str]) -> Alignment:
    """Align one verse's normalised tokens, allowing a STEP token to span several Macula tokens."""
    n, m = len(step), len(macula)
    if n == 0 or m == 0:
        return Alignment(mapping={}, matches=0, total=n)

    score = [[0] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple[str, int]]] = [[("gap_step", 0)] * (m + 1) for _ in range(n + 1)]
    for j in range(1, n + 1):
        score[j][0] = j * GAP_SCORE
        back[j][0] = ("gap_step", 0)
    for i in range(1, m + 1):
        score[0][i] = i * GAP_SCORE
        back[0][i] = ("gap_macula", 0)

    for j in range(1, n + 1):
        for i in range(1, m + 1):
            best = score[j - 1][i - 1] + (
                MATCH_SCORE if step[j - 1] == macula[i - 1] else -MATCH_SCORE
            )
            choice: tuple[str, int] = (
                "match" if step[j - 1] == macula[i - 1] else "substitution",
                1,
            )
            accumulated = ""
            for width in range(1, min(MAX_CONCAT, i) + 1):
                accumulated = macula[i - width] + accumulated
                if accumulated == step[j - 1]:
                    candidate = score[j - 1][i - width] + MATCH_SCORE
                    if candidate > best:
                        best = candidate
                        choice = ("concat", width)
            candidate = score[j - 1][i] + GAP_SCORE
            if candidate > best:
                best = candidate
                choice = ("gap_step", 0)
            candidate = score[j][i - 1] + GAP_SCORE
            if candidate > best:
                best = candidate
                choice = ("gap_macula", 0)
            score[j][i] = best
            back[j][i] = choice

    mapping: dict[int, int] = {}
    matches = 0
    j, i = n, m
    while j > 0 and i > 0:
        kind, width = back[j][i]
        if kind == "match":
            mapping[j - 1] = i - 1
            matches += 1
            j -= 1
            i -= 1
        elif kind == "concat":
            mapping[j - 1] = i - width
            matches += 1
            j -= 1
            i -= width
        elif kind == "gap_step":
            j -= 1
        elif kind == "gap_macula":
            i -= 1
        else:
            j -= 1
            i -= 1
    return Alignment(mapping=mapping, matches=matches, total=n)
