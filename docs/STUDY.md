# One-command study

`ss study` runs the whole workflow in one process:

1. freeze a real run from the project's approved default spec;
2. execute the chosen driver with live models and stream every event;
3. start the consultation sidecar when `--consult` is set;
4. validate `result.json`;
5. run the final panel;
6. write the auditable thesis;
7. audit the result, panel and thesis;
8. generate a dedicated review page (`reports/<id>.html`) and open it.

## PowerShell wrapper

`scripts/study.ps1` chooses the right Python environment:

- Python 3.13 + `ag2` when consultation or the final panel uses AG2;
- Python 3.13 + `crewai` for the CrewAI driver;
- the default 3.14 environment otherwise.

```powershell
# Real run, AG2 final panel, no consultation
.\scripts\study.ps1 -Out runs\study-01

# Same, with the consultation sidecar enabled
.\scripts\study.ps1 -Out runs\study-01 -Consult

# Structural dry run: no network calls
.\scripts\study.ps1 -Out runs\study-dry `
  -Llm fake -ConsultRunner fake -PanelRunner fake -ThesisLlm fake
```

The script passes `--force` only when `-Force` is supplied; `-NoUi` generates the review page
without opening a browser.

## Direct CLI

The wrapper is a convenience. The underlying command is:

```powershell
UV_PROJECT_ENVIRONMENT=.venv313 uv run --python 3.13 --extra ag2 `
  ss study --out runs/study-01 --consult
```

Use the default environment when the final panel is fake and consultation is off:

```powershell
uv run ss study --out runs/study-01 --panel-runner fake
```

## Options

| Option | Default | Meaning |
|---|---|---|
| `--out` | `runs/study-01` | Run directory |
| `--driver` | `scripted` | Orchestration driver |
| `--llm` | `live` | Analyst/synthesis/verification models |
| `--consult` | off | Run the consultation sidecar concurrently |
| `--consult-runner` | `ag2` | `ag2` or `fake` |
| `--panel-runner` | `ag2` | `ag2`, `fake` or `none` |
| `--thesis-llm` | `live` | `live` or `fake` |
| `--token-budget` | `20000` | Pack construction budget |
| `--consult-deadline` | `300` | Seconds synthesis waits for answers |
| `--max-rounds` | `2` | Scripted synthesis/verification rounds |
| `--force` | off | Replace an existing run directory |
| `--no-ui` | off | Generate the page without opening it |

## What is streamed

The command writes `runs/<id>/events.jsonl` and echoes the same events:

- model deltas for analyst, synthesis, verification and thesis writing;
- findings and questions as they are written;
- consultation starts, AG2 panel messages and conclusions;
- final-panel messages, verdict and concerns;
- run totals and errors.

For a second terminal:

```powershell
uv run ss watch --run runs\study-01
```

For a finished run:

```powershell
uv run ss watch --run runs\study-01 --tail 40 --no-follow
```

The consultation and final-panel messages come from polling the AG2 group-chat transcript, so
they appear speaker by speaker while the debate is happening.

## Outputs

| File | Contents |
|---|---|
| `run.json`, `packs.json`, `prompts/` | Frozen inputs and hashes |
| `blackboard.sqlite` | Findings, questions, consultations and decisions |
| `result.json` | Validated study result |
| `panel.json` | Final-panel transcript, verdict, concerns and dissent |
| `thesis.json`, `thesis.md` | Auditable thesis and rendered document |
| `audit.json` | Structural audit checks and errors |
| `events.jsonl` | Full live trace |
| `reports/<id>.html` | Review page for this run |
| `theses/<id>/` | Tracked snapshot: thesis, panel and audit |

`runs/` and `reports/` are gitignored. The event log contains model output and should be treated
as local research data. `theses/<id>/` is the curated snapshot intended for source control; it
contains the thesis, panel review and audit result, not the frozen packs or blackboard.
