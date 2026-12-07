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

Transient failures — 408, 425, 429 rate limits without quota wording, and 5xx — are retried up
to three times with exponential backoff (2 s, 4 s, 8 s). Quota refusals are never retried.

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

## Prompt size and compaction

The pack budget counts **original-language tokens**. It is not a prompt-token estimate. The
analyst prompt is now built by `pipeline/pack_prompt.py`, which keeps only the fields an
analyst needs and writes UTF-8 directly instead of ASCII-escaping every Hebrew and Greek
character as `\uXXXX`. The escaping was the largest hidden cost: it inflated the payload
roughly 4× and tokenised badly.

Measured on `pack-001` of the frozen comparison run:

| Payload | Characters | Live input tokens |
|---|---:|---:|
| Original full dump, ASCII-escaped | ~850,000 | ~503,000 |
| Compact payload, UTF-8 | 183,416 | 91,289 |

One live DeepSeek Flash analyst call returned **11 findings and 6 questions** for about
**$0.040** at the peak cache-miss rate. The first full live scripted study (five packs, two
verification rounds, DeepSeek-only roles) used:

| Stage | Calls | Input | Output | Cost |
|---|---:|---:|---:|---:|
| Analyst | 5 | 526,917 | 72,586 | $0.245 |
| Synthesis | 2 | 36,982 | 13,052 | $0.101 |
| Verification | 2 | 28,983 | 49,653 | $0.068 |
| **Total** | **9** | **592,882** | **135,291** | **$0.414** |

The earlier $0.15–0.25 estimate was low because it ignored thinking tokens and the revision
round. The verifier now receives only the findings the definition cites, not all findings,
which keeps its input near 20k tokens instead of 46k. The fake LLM reports 222,585 input
tokens for a full five-pack run; that is its `len(prompt) // 4` estimate, not a real tokenizer.

The first OpenHands run used 40,536 input / 3,727 output tokens for the agent plus synthesis
and verification, **$0.0595** total. The agent receives one bounded sample per pack, so this is
not directly comparable to the full-pack analyst runs.

The five-driver live matrix (three runs each) cost **$4.50** in total: scripted $1.005,
LangGraph $1.027, CrewAI $1.214, OpenHands $0.185, Temporal $1.072. Provider-side totals will
differ slightly with cache hits and off-peak rates.

`max_tokens` defaults to 65,536 because DeepSeek thinking mode consumes a large share of the
completion budget; 32,000 still truncated one verification reply. Truncation is detected from
`finish_reason == "length"` and raised as a clear provider error. Structured replies get one
repair retry: if the first reply fails contract validation — including unknown finding targets
or a wrong definition target — the model receives the validation error and its previous reply
and is asked for corrected JSON. Finding IDs are matched ignoring case and punctuation, so a
hyphenation slip resolves without another call. Analyst evidence refs must be occurrence IDs
from the pack, and definition occurrences must come from the findings' evidence; both are
validated before the repair retry. `Finding.stats` accepts numeric or categorical string
values.

Do not use `pack.token_count` to estimate spend. Use `StudyResult.usage_total` or the provider
console.

## Why there is no forwarding proxy

A local HTTP proxy would only be needed by a component that makes its own model calls outside
`LLMClient`. Four drivers call `StageOps` in-process, so the ledger sees every request.
OpenHands now runs the model call in the SDK process (the container executes tools only) and
imports the SDK's aggregated usage into the analyst ledger. No driver makes unaccounted
provider calls, so the proxy remains unnecessary.

## Tests

- `tests/unit/test_budget.py`: per-stage arithmetic, four cap dimensions, thread safety, marker
  stripping.
- `tests/unit/test_openai_client.py`: usage parsing, cost, marker stripping, JSON-mode fallback,
  quota refusals, reasoning-only replies.
- `tests/unit/test_probe.py`: full matrix, rejected JSON mode, missing credential, HTTP failure,
  matrix serialisation.
