# Driver comparison

The comparison asks what changes when the same pipeline runs under different control-flow
frameworks. Inputs and model roles are held constant; only the driver changes.

## Metrics

- research-content parity, using a hash that ignores run identity, driver, timings and
  verifier context IDs. With the fake LLM this should be identical across drivers; with live
  models it is a diagnostic, because sampling can legitimately change a definition;
- wall-clock time and per-stage time;
- calls, input/output tokens and estimated cost;
- verification rounds;
- spread across repetitions.

Transient provider failures (408, 425, 429 rate limits, 5xx) are retried up to three times
with exponential backoff; retries are included in wall time and only successful calls appear
in usage. Quota refusals are never retried.

## Inputs are frozen

Every comparison run is a prepared run (`ss prepare-run`), so the spec, packs, prompts and
hashes are recorded. `ss compare` reports the distinct spec and pack hashes. If they differ,
the report adds a note and the comparison is not like-for-like.

## Commands

```powershell
# Zero-cost mechanics matrix: scripted, LangGraph, CrewAI
.\scripts\run_all.ps1 -Drivers scripted,langgraph,crewai -Runs 3 -Llm fake -Force

# All five, live (needs Docker, the Temporal server and provider budget)
.\scripts\run_all.ps1 -Runs 3 -Llm live -Force

# Add live repetitions 2–3 without replacing the valid run-01 results
.\scripts\run_all.ps1 -Runs 2 -StartRun 2 -Llm live -Force

# Regenerate a report from existing runs
uv run ss compare --root runs/compare `
  --out reports/comparison.md --json-out reports/comparison.json
```

`run_all.ps1` prepares one run per driver and repetition, executes the driver, runs
`ss assemble`, and finally `ss compare`. CrewAI is executed in `.venv313` under Python 3.13.
In fake mode, OpenHands and Temporal are skipped because their CLI paths need Docker or the
Temporal server.

## Offline matrix (2026-12-07)

Fake LLM, three repetitions per driver, same frozen spec and packs, after prompt compaction:

| Driver | Median wall (s) | Spread (s) | Calls | Input tokens | Cost | Median rounds |
|---|---:|---:|---:|---:|---:|---:|
| scripted | 0.035 | 0.035–0.036 | 7 | 222,585 | $0.00 | 1 |
| langgraph | 0.035 | 0.033–0.037 | 7 | 222,585 | $0.00 | 1 |
| crewai | 0.370 | 0.367–0.374 | 7 | 222,585 | $0.00 | 1 |

Per-stage medians:

| Driver | Analyst | Synthesis | Verification |
|---|---:|---:|---:|
| scripted | 0.030 | 0.005 | 0.002 |
| langgraph | 0.029 | 0.002 | 0.003 |
| crewai | 0.278 | 0.036 | 0.055 |

Research-content parity: **yes** — all nine runs share the hash `713963950859`.

These numbers measure orchestration overhead only. The fake LLM returns instantly, so no
model latency is included. CrewAI's ~10× wall-time overhead comes from crew/task construction
and thread scheduling; LangGraph is close to plain asyncio. The 222,585 input tokens are the
fake client's `len(prompt) // 4` estimate; they fell from 1,034,911 after prompt compaction.

## Prompt compaction (2026-12-07)

The analyst payload was rewritten to keep only the fields an analyst needs and to emit UTF-8
instead of ASCII-escaping Hebrew and Greek. On one real pack the payload went from about
850,000 characters to 183,416; one live DeepSeek Flash call used **91,289 input tokens** and
returned 11 findings and 6 questions for about **$0.040**. See [Budget and probe](BUDGET.md).

## First live study (2026-12-07)

Scripted driver with DeepSeek-only roles because Gemini returns HTTP 402. Two verification
rounds; `ss assemble` accepts the result.

| Measure | Value |
|---|---:|
| Calls | 9 (5 analyst, 2 synthesis, 2 verification) |
| Wall | 325 s |
| Input tokens | 592,882 |
| Output tokens | 135,291 |
| Cost | $0.414 |
| Findings / questions | 50 / 24 |
| Definition | `spirit-v1-biblical-usage-clusters` |
| Supporting findings / occurrences | 42 / 44 |
| Verification blocking issues | 3 → 0 |

The verifier raised three blocking issues in round one; the revised definition passed round
two with none. The 24 unresolved items are open analyst questions because consultation was
off. This is one study, not the matrix.

## OpenHands live study (2026-12-07)

The SDK runtime produced a valid result from five bounded pack samples: 5 findings, 2
verification rounds with blocking issues 2 → 0, definition
`greek-pneuma-usage-clusters-v1`, 0 unresolved, **$0.0595**. The agent conversation took 18.3 s;
its SDK usage (40,536 input / 3,727 output tokens) was imported into the analyst stage. The
bounded sample makes this cheaper and narrower than the full-pack analyst runs, so it is a
driver difference to report, not a like-for-like token comparison.

## Live matrix (three repetitions, 2026-12-07)

Full ensemble: analyst `deepseek-flash`, synthesis `deepseek-pro`, verification
`gemini-flash`. All 15 runs pass `ss assemble`; the total matrix cost was **$4.50**.

| Driver | Runs | Median wall (s) | Spread (s) | Calls | Input tokens | Output tokens | Cost (USD) | Rounds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| crewai | 3 | 265.3 | 240.6–298.2 | 9.0 | 573,324 | 105,482 | $0.3800 | 1.0 |
| langgraph | 3 | 197.5 | 194.9–209.0 | 7.0 | 563,788 | 90,224 | $0.3383 | 1.0 |
| openhands | 3 | 154.6 | 149.8–186.9 | 5.0 | 54,422 | 12,165 | $0.0627 | 2.0 |
| scripted | 3 | 225.2 | 222.3–235.7 | 7.0 | 565,695 | 86,117 | $0.3427 | 1.0 |
| temporal | 3 | 158.6 | 151.7–265.4 | 7.0 | 571,608 | 90,027 | $0.3347 | 1.0 |

Per-stage medians are in `reports/comparison.md`.

**What orchestration changed.** Holding the model ensemble and frozen packs constant, the
in-process drivers land within roughly 25% of each other on wall time. LangGraph has the
tightest spread (194.9–209.0 s) and is the quickest of the full-context drivers at the median.
Scripted is stable around 225 s. Temporal is close at 158.6 s median but has a long tail
(265.4 s on one run with 9 calls). CrewAI is the slowest and most variable (240.6–298.2 s;
9 calls in two of three runs), reflecting crew/task construction and an extra repair or
revision round. OpenHands is fastest and cheapest, but it receives one bounded sample per pack
and writes one finding per pack, so its numbers are **not like-for-like** with the full-context
drivers.

Live content hashes differ across every run: sampling changes the definitions. That is why the
live matrix reports medians and spread, while the offline fake-LLM matrix is the exact-parity
gate. The remaining post-matrix item is the separate `--consult on` experiment.

## Consultation experiment

Run separately with `--consult on`; never mix it into the baseline. The P5 path (`ss ask`,
`ss consult serve`, `ss run --consult --consult-deadline`) works offline with the fake panel
and live with AG2. The experiment compares definitions and recorded dissent with consultation
off and on, on the same frozen run.

## Reviewing raw findings

Raw analyst findings are blackboard entries, not part of `result.json`. `ss findings` renders
every finding next to the final definition and verification rounds, and separates the findings
the definition cites from the raw findings it did not cite.

```powershell
uv run ss findings --run runs/compare/scripted/run-01
uv run ss findings --root runs/compare --out reports/findings-live.md --json-out reports/findings-live.json
```

For one run the report defaults to `reports/findings-<driver>-<run>.md`. Each row shows the
analyst, confidence, method, evidence refs and claim; the definition section lists the cited
findings and the uncited remainder; the verification section shows every check, verdict and
blocking issue. Consultations now include the full transcript and dissent. `--json-out` provides
the same data machine-readably.

The HTML review page has the same run data in a filterable form:

```powershell
uv run ss ui --run runs/compare/scripted/run-01
uv run ss ui --runs-root runs/compare
```

Its **Analyst findings**, **Synthesis** and **Consultation panel** tabs filter by run, pack, confidence,
analyst, cited status, question status and free text, and link every occurrence citation back to the
corpus window. See [Review tool](REVIEW_TOOL.md).

## Report artefacts

- `reports/comparison.md` — human-readable tables and parity verdict
- `reports/comparison.json` — the same data in machine-readable form

Both are gitignored; regenerate them from `runs/compare`.
