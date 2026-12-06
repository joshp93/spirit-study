"""Thread-safe usage accounting with optional local caps."""

from __future__ import annotations

import threading
from dataclasses import dataclass

from spirit_study.contracts.result import Usage
from spirit_study.pipeline.usage import add_usage, zero_usage


@dataclass(frozen=True)
class BudgetCaps:
    """Optional local ceilings. Providers remain the primary budget authority."""

    max_calls: int | None = None
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    max_cost_usd: float | None = None


class BudgetExceeded(RuntimeError):
    """A local budget cap was crossed after recording a call."""

    def __init__(self, dimension: str, limit: float, observed: float):
        super().__init__(
            f"budget cap exceeded: {dimension} reached {observed} (limit {limit})"
        )
        self.dimension = dimension
        self.limit = limit
        self.observed = observed


class BudgetLedger:
    """Accumulate usage per stage and across a run."""

    def __init__(self, caps: BudgetCaps | None = None):
        self.caps = caps or BudgetCaps()
        self._lock = threading.Lock()
        self._stage_usage: dict[str, Usage] = {}

    def record(self, stage: str, usage: Usage) -> None:
        """Add one call's usage to a stage and enforce local caps."""
        with self._lock:
            current = self._stage_usage.get(stage, zero_usage())
            self._stage_usage[stage] = add_usage(current, usage)
            self._check_locked()

    def usage_for(self, stage: str) -> Usage:
        """Return accumulated usage for one stage."""
        with self._lock:
            return self._stage_usage.get(stage, zero_usage())

    @property
    def usage(self) -> Usage:
        """Return accumulated usage across all stages."""
        with self._lock:
            return self._total_locked()

    def check(self) -> None:
        """Raise when accumulated usage exceeds a local cap."""
        with self._lock:
            self._check_locked()

    def _total_locked(self) -> Usage:
        """Sum every stage while the lock is held."""
        total = zero_usage()
        for usage in self._stage_usage.values():
            total = add_usage(total, usage)
        return total

    def _check_locked(self) -> None:
        """Enforce every configured cap while the lock is held."""
        total = self._total_locked()
        checks = (
            ("calls", self.caps.max_calls, total.calls),
            ("input_tokens", self.caps.max_input_tokens, total.input_tokens),
            ("output_tokens", self.caps.max_output_tokens, total.output_tokens),
            (
                "estimated_cost_usd",
                self.caps.max_cost_usd,
                total.estimated_cost_usd,
            ),
        )
        for dimension, limit, observed in checks:
            if limit is not None and observed > limit:
                raise BudgetExceeded(dimension, limit, observed)
