# Spirit Study — project instructions

## What this is

A learning project: the same agent pipeline implemented under six orchestration frameworks so they can
be compared. The spine is written once; drivers differ only in control flow.

## Commands

- `uv sync --extra dev` — install
- `uv run ss --help` — CLI
- `uv run pytest` — tests
- `uv run ruff check .` — lint
- `uv run ruff format .` — format

## Environment

- Python 3.14 default; 3.13 only for the CrewAI driver (`uv run --python 3.13 --extra crewai`).
- Model access is DeepSeek and Gemini through OpenAI-compatible endpoints. Never use an Anthropic-only
  client; this project deliberately has no Claude dependency.
- Strip the `[1m]` suffix from any model id before it reaches an HTTP request.

## Conventions

- Functional style, module per concern, concise Google-style docstrings.
- No inline commentary; if code needs explanation, move it into a named function.
- `contracts/` must not import from `pipeline/`, `store/`, or `drivers/`.
- Do not stage or commit unless explicitly asked.

## Research invariants

- Select occurrences by Strong's **base number**, never by the G/H sense letter. The letter is editorial
  opinion and is stored only as `editor_sense_hint`.
- No absence claim without witness coverage.
- Sense clusters are induced blind, then compared to the editorial split.

## Data licences

Combined derived data is CC BY-NC-SA. Raw downloads are gitignored and never redistributed.
