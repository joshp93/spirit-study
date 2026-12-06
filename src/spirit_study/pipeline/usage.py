"""Deterministic usage arithmetic."""

from __future__ import annotations

from spirit_study.contracts.result import Usage


def add_usage(left: Usage, right: Usage) -> Usage:
    """Return the sum of two usage records."""
    return Usage(
        calls=left.calls + right.calls,
        input_tokens=left.input_tokens + right.input_tokens,
        output_tokens=left.output_tokens + right.output_tokens,
        estimated_cost_usd=left.estimated_cost_usd + right.estimated_cost_usd,
    )


def zero_usage() -> Usage:
    """Return an empty usage record."""
    return Usage()
