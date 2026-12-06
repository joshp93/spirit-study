"""Deterministic sequence alignment for witness text against the base spine."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

MATCH_SCORE = 2.0
GAP_SCORE = -1.0
SUBSTITUTION_SCORE = -1.0
MIN_SIMILARITY = 0.6
MAX_CONCAT = 3


@dataclass(frozen=True)
class SequenceAlignment:
    """A mapping from base token positions to witness token positions."""

    mapping: dict[int, tuple[int, ...]]
    matched_base: int
    matched_witness: int
    base_total: int
    witness_total: int

    @property
    def confidence(self) -> float:
        """Return the share of tokens accounted for on both sides."""
        denominator = self.base_total + self.witness_total
        return (self.matched_base + self.matched_witness) / denominator if denominator else 0.0

    def witness_positions(self, index: int) -> tuple[int, ...] | None:
        """Return the witness positions aligned to one base position, if any."""
        return self.mapping.get(index)


def similarity(left: str, right: str) -> float:
    """Return a deterministic similarity score in ``[0, 1]`` for two tokens."""
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    if left.startswith(right) or right.startswith(left):
        return len(min(left, right, key=len)) / len(max(left, right, key=len))
    return SequenceMatcher(None, left, right).ratio()


def align_tokens(
    base: Sequence[str],
    witness: Sequence[str],
    min_similarity: float = MIN_SIMILARITY,
    max_concat: int = MAX_CONCAT,
) -> SequenceAlignment:
    """Align normalised base tokens to witness tokens.

    A base token may match a concatenation of up to ``max_concat`` witness tokens,
    which covers languages where the base spine keeps a prefix attached to its word.
    """
    n, m = len(base), len(witness)
    if n == 0 or m == 0:
        return SequenceAlignment({}, 0, 0, n, m)

    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple[str, int]]] = [[("none", 0)] * (m + 1) for _ in range(n + 1)]
    for j in range(1, n + 1):
        score[j][0] = j * GAP_SCORE
        back[j][0] = ("gap_base", 0)
    for i in range(1, m + 1):
        score[0][i] = i * GAP_SCORE
        back[0][i] = ("gap_witness", 0)

    for j in range(1, n + 1):
        for i in range(1, m + 1):
            best = score[j - 1][i - 1] + SUBSTITUTION_SCORE
            choice: tuple[str, int] = ("substitution", 1)
            single = similarity(base[j - 1], witness[i - 1])
            if single >= min_similarity:
                candidate = score[j - 1][i - 1] + MATCH_SCORE * single
                if candidate > best:
                    best = candidate
                    choice = ("match", 1)

            for width in range(2, min(max_concat, i) + 1):
                joined = "".join(witness[i - width : i])
                if joined == base[j - 1]:
                    candidate = score[j - 1][i - width] + MATCH_SCORE
                    if candidate > best:
                        best = candidate
                        choice = ("concat", width)

            candidate = score[j - 1][i] + GAP_SCORE
            if candidate > best:
                best = candidate
                choice = ("gap_base", 0)
            candidate = score[j][i - 1] + GAP_SCORE
            if candidate > best:
                best = candidate
                choice = ("gap_witness", 0)
            score[j][i] = best
            back[j][i] = choice

    mapping: dict[int, tuple[int, ...]] = {}
    matched_base = 0
    matched_witness = 0
    j, i = n, m
    while j > 0 and i > 0:
        kind, width = back[j][i]
        if kind in {"match", "concat"}:
            mapping[j - 1] = tuple(range(i - width, i))
            matched_base += 1
            matched_witness += width
            j -= 1
            i -= width
        elif kind == "gap_base":
            j -= 1
        elif kind == "gap_witness":
            i -= 1
        else:
            j -= 1
            i -= 1
    return SequenceAlignment(mapping, matched_base, matched_witness, n, m)
