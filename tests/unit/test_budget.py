from __future__ import annotations

import concurrent.futures

import pytest

from spirit_study.budget.ledger import BudgetCaps, BudgetExceeded, BudgetLedger
from spirit_study.contracts.result import Usage
from spirit_study.llm.model_id import strip_model_markers


def test_ledger_accumulates_per_stage() -> None:
    ledger = BudgetLedger()
    ledger.record("analyst", Usage(calls=1, input_tokens=10, output_tokens=2))
    ledger.record("analyst", Usage(calls=1, input_tokens=5, output_tokens=1))
    ledger.record(
        "synthesis", Usage(calls=1, input_tokens=100, output_tokens=20)
    )

    assert ledger.usage_for("analyst").calls == 2
    assert ledger.usage_for("analyst").input_tokens == 15
    assert ledger.usage_for("synthesis").output_tokens == 20
    assert ledger.usage.calls == 3
    assert ledger.usage.input_tokens == 115
    assert ledger.usage.output_tokens == 23


def test_ledger_returns_zero_for_an_unknown_stage() -> None:
    assert BudgetLedger().usage_for("missing").calls == 0


def test_ledger_enforces_call_cap() -> None:
    ledger = BudgetLedger(BudgetCaps(max_calls=2))
    ledger.record("analyst", Usage(calls=1))
    ledger.record("analyst", Usage(calls=1))

    with pytest.raises(BudgetExceeded, match="calls"):
        ledger.record("analyst", Usage(calls=1))


def test_ledger_enforces_input_token_cap() -> None:
    ledger = BudgetLedger(BudgetCaps(max_input_tokens=100))

    with pytest.raises(BudgetExceeded, match="input_tokens"):
        ledger.record("analyst", Usage(calls=1, input_tokens=101))


def test_ledger_enforces_output_token_cap() -> None:
    ledger = BudgetLedger(BudgetCaps(max_output_tokens=100))

    with pytest.raises(BudgetExceeded, match="output_tokens"):
        ledger.record("analyst", Usage(calls=1, output_tokens=101))


def test_ledger_enforces_cost_cap() -> None:
    ledger = BudgetLedger(BudgetCaps(max_cost_usd=0.01))

    with pytest.raises(BudgetExceeded, match="estimated_cost_usd"):
        ledger.record(
            "synthesis", Usage(calls=1, estimated_cost_usd=0.02)
        )


def test_ledger_records_are_thread_safe() -> None:
    ledger = BudgetLedger()

    def record(_index: int) -> None:
        ledger.record("analyst", Usage(calls=1, input_tokens=1))

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(record, range(200)))

    assert ledger.usage.calls == 200
    assert ledger.usage.input_tokens == 200


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("deepseek-flash", "deepseek-flash"),
        ("deepseek-flash[1m]", "deepseek-flash"),
        ("deepseek-flash [1m]", "deepseek-flash"),
        ("gemini-3.8-flash[1m][200k]", "gemini-3.8-flash"),
        ("  qwen3.8-max  ", "qwen3.8-max"),
    ],
)
def test_strip_model_markers(raw: str, expected: str) -> None:
    assert strip_model_markers(raw) == expected
