# Budget, metering and capability probing

Every model call returns a `usage` block. The project records it, prices it and can stop a run
at a local ceiling. A separate probe asks each endpoint what it actually supports before a
driver depends on a feature.

## Metering

`StageOps` sends every request through the `LLMClient` seam. `OpenAICompatibleClient` parses
`prompt_tokens` and `completion_tokens`, calls `config/pricing.py`, and returns a `Usage`
record. `BudgetLedger` accumulates those records per stage and across the run.

| Field | Meaning |
|---|---|
| `calls` | Number of completed calls |
| `input_tokens` | Prompt tokens reported by the provider |
| `output_tokens` | Completion tokens reported by the provider |
| `estimated_cost_usd` | Tokens × the profile's per-million prices |

The ledger is thread-safe, so concurrent analysts and a live driver can record at the same
time. `StudyResult.stages` and `StudyResult.usage_total` come from it.

Prices in `models.yaml` are USD per million tokens, checked against the providers' pricing
pages on 2026-12-06:

| Profile | Input | Output |
|---|---:|---:|
| `deepseek-flash` | $0.30 | $1.20 |
| `deepseek-pro` | $1.32 | $3.96 |
| `gemini-flash` | $0.75 | $3.75 |
| `qwen-max` | $2.00 | $6.00 |

DeepSeek publishes peak and off-peak rates and bills cache hits separately. The profile uses
the **peak cache-miss** rate, so the estimate is a conservative upper bound: off-peak is half,
and a cached prompt can cost far less. Gemini's $0.75/$3.75 is the global standard rate
through 2026-12-31 and doubles on 2027-01-01. Qwen's rate is the Singapore international
pay-as-you-go rate.

Sources:

- <https://api-docs.deepseek.com/quick_start/pricing/>
- <https://ai.google.dev/gemini-api/docs/pricing>
- <https://www.alibabacloud.com/help/en/model-studio/model-pricing>

## Optional local caps

`BudgetCaps` sets ceilings on calls, input tokens, output tokens or cost. Caps are **off by
default**: the provider is the primary budget authority. When a cap is crossed, the call that
crossed it has already been recorded, and `BudgetExceeded` stops the run.

```python
from spirit_study.budget.ledger import BudgetCaps, BudgetLedger

ledger = BudgetLedger(BudgetCaps(max_cost_usd=5.0))
```

## Provider refusals

A pay-as-you-go account can refuse a call at any time. The client maps these to typed errors:

| Response | Error |
|---|---|
| HTTP 402 | `ProviderRefusedError` |
| HTTP 403/429 with quota or balance wording | `ProviderRefusedError` |
| Any other 4xx/5xx | `ProviderError` |

`ss run` prints the provider's message, notes that the blackboard is preserved, and exits with
code 2. Partial findings already on the board stay there. Rerun with `--force` after topping
up. No retry loop is attempted; a refusal is an operator decision, not a transient failure.

## Capability probe

```powershell
uv run ss probe --all
uv run ss probe --profile deepseek-flash --profile qwen-max --full
```

The default probe makes one small chat request per profile and records:

- whether `/chat/completions` works;
- whether `response_format: {"type": "json_object"}` is accepted;
- whether `seed` is accepted;
- latency and token usage.

`--full` adds a tool-calling request and a streaming request. Results are printed as a table
and written to `reports/capability-matrix.json` unless `--out` overrides the path.

A missing credential or a provider refusal is recorded as `ready: false` with the provider's
message. The probe does not raise, so one dead profile does not hide the others.

Live results on 2026-12-06:

| Profile | Chat | JSON | Seed | Tools | Stream | Note |
|---|---|---|---|---|---|---|
| `deepseek-flash` | yes | yes | yes | yes | yes | |
| `deepseek-pro` | yes | yes | yes | yes | yes | |
| `qwen-max` | yes | yes | yes | yes | yes | workspace endpoint |
| `gemini-flash` | no | — | — | — | — | HTTP 402, prepayment credits depleted |

## Model-id markers

Harness context markers such as `[1m]` are not part of a real model name. They are stripped
before the request body is built:

```text
deepseek-flash[1m] → deepseek-flash
```

## Prompt size vs pack budget

The pack budget counts **original-language tokens**. It is not a prompt-token estimate. One
prepared analyst pack that reports `token_count: 19,897` produced a rendered prompt of about
**500k tokens**: the JSON repeats per-word metadata, and Hebrew and Greek tokenise densely.
The provider accepted the request, and the analyst returned a valid finding once
`max_tokens` was raised to 8,000, but the cost is real.

Do not use `pack.token_count` to estimate spend. Use `StudyResult.usage_total` or the provider
console. Prompt compaction and a per-run cost ceiling are tracked as P13 work before the
five-driver comparison.

## Why there is no forwarding proxy

A local HTTP proxy would only be needed by a component that makes its own model calls outside
`LLMClient`. Four of the five drivers call `StageOps` in-process, so the ledger sees every
request. OpenHands is the exception: its container owns the model client. A passthrough proxy
may be added in P11 if OpenHands cannot report usage itself; it is deliberately not part of
P6.

## Tests

- `tests/unit/test_budget.py`: per-stage arithmetic, four cap dimensions, thread safety, marker
  stripping.
- `tests/unit/test_openai_client.py`: usage parsing, cost, marker stripping, JSON-mode fallback,
  quota refusals, reasoning-only replies.
- `tests/unit/test_probe.py`: full matrix, rejected JSON mode, missing credential, HTTP failure,
  matrix serialisation.
