# Spirit Study

A multi-framework agent orchestration study of the biblical lexeme "spirit" — Hebrew רוּחַ
(*ruach*, H7307/H7308) and Greek πνεῦμα (*pneuma*, G4151).

The research question is secondary to the engineering question: what changes when the same pipeline is
orchestrated by LangGraph, a plain asyncio script, CrewAI, AG2, OpenHands, and Temporal?

## Stack

- Python 3.14 (3.13 only for CrewAI), managed by `uv`
- Pydantic contracts, SQLite corpus store
- Six orchestration drivers sharing one spine
- Blackboard as the source of truth, with an async AG2 consultation service
- STEPBible, SBLGNT, Macula, CNTR, ETCBC DSS, public-domain English translations

## Setup

```powershell
uv sync --extra dev
uv run ss --help
```

Model credentials are read from the environment or a local `.env`:

```text
DEEPSEEK_API_KEY=...
GEMINI_API_KEY=...
```

`ANTHROPIC_AUTH_TOKEN` is accepted as a fallback for `DEEPSEEK_API_KEY` because that is how the current
shell is configured.

## Status

P0 — project skeleton and CLI. See `C:\Users\Joshu\.claude\plans\dreamy-mapping-tide.md` for the full plan.

## Data licences

Derived data combines CC BY 4.0, CC BY-SA 4.0 and CC BY-NC 4.0 sources. The combined dataset is
**CC BY-NC-SA** and is not for commercial use. Raw source files are not redistributed. Attribution is
recorded in `NOTICE` as sources are added.
