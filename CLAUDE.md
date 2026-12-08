# Spirit Study — project instructions

## What this is

A learning project: the same agent pipeline implemented under five orchestration drivers so they can
be compared, with AG2 providing the shared consultation service rather than a sixth driver. The spine
is written once; drivers differ only in control flow.

## Commands

- `uv sync --extra dev` — install
- `uv run ss --help` — CLI
- `uv run ss prepare-run --out runs/<id> --approve` — freeze a run
- `uv run ss run --driver fake --run runs/<id>` — offline fixture driver
- `uv run ss run --driver scripted|langgraph --llm fake --run runs/<id>` — offline drivers
- `UV_PROJECT_ENVIRONMENT=.venv313 uv run --python 3.13 --extra crewai ss run --driver crewai --llm fake --run runs/<id>` — CrewAI driver
- `uv run ss run --driver openhands|temporal --run runs/<id>` — live Docker / server paths
- `uv run ss run --trace --run runs/<id>` — stream model output and stage events
- `uv run ss watch --run runs/<id>` — follow a run's live event log in another terminal
- `uv run ss study --out runs/<id>` — prepare, run, panel, thesis, audit and open the UI
- `.\scripts\study.ps1 -Out runs/<id> -Consult` — the same under the AG2 Python 3.13 environment
- `uv run ss assemble --run runs/<id>` — validate `result.json`
- `uv run ss findings --run runs/<id>` — raw findings vs the validated conclusion
- `uv run ss panel --run runs/<id> --runner fake` — final panel review (AG2 under 3.13)
- `uv run ss thesis --run runs/<id>` — auditable thesis from recorded evidence
- `uv run ss audit --run runs/<id>` — result, panel and thesis traceability audit
- `uv run ss ui --run runs/<id>` — corpus and run review page (findings, synthesis, consultations)
- `uv run ss ask --run runs/<id> --question "..."` — raise a consultation question
- `uv run ss consult serve --run runs/<id> --runner fake` — offline panel
- `uv run --python 3.13 --extra ag2 ss consult serve --run runs/<id> --runner ag2` — AG2 panel
- `uv run --python 3.13 --extra ag2 ss panel --run runs/<id> --runner ag2` — AG2 final panel
- `uv run ss mcp serve --run runs/<id> --transport stdio` — MCP tools
- `.\scripts\run_all.ps1 -Drivers scripted,langgraph,crewai -Runs 3 -Llm fake` — comparison matrix
- `uv run ss compare --root runs/compare --out reports/comparison.md` — compare runs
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
