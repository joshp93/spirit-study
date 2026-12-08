# Thesis snapshots

Each directory is a curated, tracked snapshot of one completed study:

- `thesis.md` — the readable thesis
- `thesis.json` — claims, support references and writer usage
- `panel.json` — the final-panel transcript, verdict, concerns and dissent
- `audit.json` — the structural audit result

The full run remains under `runs/<run-id>/`: frozen inputs, blackboard, `result.json`,
`events.jsonl` and the rendered review page. `runs/` is gitignored because it also contains
raw model output, prompts and large packs. The thesis snapshot is the small part worth keeping
in source control.

`ss study` publishes a snapshot to `theses/<run-id>/` after the audit. `ss thesis` does the
same; use `--no-publish` to skip it. Snapshots are ordinary files, so commit them when the run
is worth keeping.

Run `final-01` was generated with the scripted driver, consultation enabled, AG2 final panel and
live `deepseek-pro` thesis writer. Its audit passed with no errors.
