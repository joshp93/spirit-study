# Observability

A run is not a black box. `ss run --trace` writes a JSONL event log and echoes it to the
terminal, and `ss watch` follows the same log from another terminal. `ss study` does the whole
pipeline and streams the driver, consultations and final panel into one terminal.

The consultation and final panels emit `panel_message` events while the AG2 group chat is
running, so their speaker-by-speaker discussion appears in real time. `ss consult serve --trace`
and `ss panel --trace` do the same when those steps are run separately.

## Watching a run

Terminal 1:

```powershell
uv run ss run --driver scripted --llm live --run runs/my-run --trace --force
```

Terminal 2, started before or during the run:

```powershell
uv run ss watch --run runs/my-run
```

`ss watch` follows `runs/my-run/events.jsonl`. Use `--no-from-start` to ignore existing lines,
or `--no-follow` to print the current log and exit. For a finished run, print only the last
few events:

```powershell
uv run ss watch --run runs/my-run --tail 40 --no-follow
```

## What appears

| Event | Meaning |
|---|---|
| `run_start`, `run_end`, `run_error` | Run lifecycle and final calls/cost |
| `pack_start` | One analyst pack has begun |
| `call_start`, `call_end` | One model call, its profile, tokens, cost and duration |
| `delta` | Streamed model output, with channel `content` or `reasoning` |
| `finding` | A finding was written to the blackboard |
| `question` | An analyst question was raised |
| `definition` | A synthesis definition was written |
| `verification` | A verification round finished |
| `consultation_wait`, `consultation_result` | Synthesis waited for the panel |
| `thesis_start`, `thesis_end` | Thesis writer progress |

When the provider supports streaming, deltas arrive while the model is generating. The
`reasoning` channel is whatever the provider exposes as reasoning content; it is not a private
chain-of-thought feed.

The full parsed response is written at `call_end` when streaming is unavailable, so the log is
still useful with the fake LLM or a non-streaming provider.

## Scope

- In-process drivers (fake, scripted, LangGraph, CrewAI) stream analyst, synthesis and
  verification calls.
- OpenHands streams its synthesis and verification calls; the SDK agent conversation is recorded
  by OpenHands itself and is not merged into this event log.
- Temporal activities do not currently attach the event sink; watch the blackboard and
  `result.json` instead. The workflow still writes the same findings and definitions.
- `ss thesis --trace` streams the writer call into the same log.
- The final panel is a bounded AG2 group chat; its transcript is written to `panel.json`, not
  streamed into `events.jsonl`.

## Format

Each line is one JSON object:

```json
{"ts":"2026-12-07T16:00:00.000+00:00","kind":"call_start","task":"analyst","label":"pack-001"}
```

The file is append-only and gitignored with the rest of `runs/`. It contains model output and
should be treated like the blackboard: local research data, not a public artefact.
