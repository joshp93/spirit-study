"""Command line interface for Spirit Study."""

from __future__ import annotations

import sys

import typer
from rich.console import Console

from spirit_study import __version__
from spirit_study.config.env import load_settings
from spirit_study.config.registry import load_profiles


def _configure_stdout() -> None:
    """Force UTF-8 stdio so Hebrew and Greek render on Windows."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


_configure_stdout()

app = typer.Typer(
    help="Spirit Study - a multi-framework agent orchestration study.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


def _pending(command: str) -> None:
    """Report that a command is not implemented yet."""
    console.print(f"[yellow]{command} is not implemented yet[/yellow]")
    raise typer.Exit(code=1)


@app.command()
def version() -> None:
    """Print the project version."""
    console.print(f"spirit-study {__version__}")


@app.command()
def profiles() -> None:
    """List model profiles and whether credentials are present."""
    settings = load_settings()
    for name, profile in sorted(load_profiles().items()):
        present = bool(getattr(settings, profile.api_key_env.lower(), None))
        state = "[green]ready[/green]" if present else "[red]no key[/red]"
        console.print(f"{name:<16} {profile.model:<20} {state}")


@app.command()
def fetch() -> None:
    """Download corpus sources into data/raw."""
    from spirit_study.ingest.download import fetch_stepbible

    records = fetch_stepbible()
    for record in records:
        megabytes = int(record["bytes"]) / 1_048_576
        console.print(f"{record['name']:<70} {megabytes:6.1f} MB  {record['sha256'][:12]}")
    console.print(f"[green]downloaded {len(records)} files[/green]")


@app.command()
def build_db() -> None:
    """Build the SQLite corpus database."""
    from spirit_study.ingest.build import build_database

    with console.status("building corpus..."):
        summary = build_database()
    console.print(
        f"tokens: {summary['tokens']:,}  editions: {summary['editions']:,}  "
        f"variants: {summary['variants']}"
    )


@app.command()
def counts() -> None:
    """Print occurrence counts and enforce the corpus gate."""
    from spirit_study.config.paths import database_path
    from spirit_study.ingest.stepbible.verify import NT_BASES, OT_BASES, verify_counts
    from spirit_study.store.db import connect
    from spirit_study.store.queries import edition_counts, token_counts, variant_counts

    if not database_path().exists():
        console.print("[red]database missing; run `ss build-db` first[/red]")
        raise typer.Exit(code=1)

    connection = connect()
    _measured, errors = verify_counts(connection)
    for row in token_counts(connection, OT_BASES + NT_BASES):
        console.print(f"{row['corpus']:<12} {row['strong_base']:<8} {row['occurrences']:>5}")
    console.print("editions:")
    for row in edition_counts(connection):
        console.print(f"  {row['edition']:<8} {row['occurrences']:>4}")
    for row in variant_counts(connection):
        console.print(f"variant-only {row['strong_base']}: {row['occurrences']}")
    if errors:
        for error in errors:
            console.print(f"[red]{error}[/red]")
        raise typer.Exit(code=1)
    console.print("[green]corpus gate passed[/green]")


@app.command()
def prepare_run() -> None:
    """Prepare a run directory from an approved lexeme spec."""
    _pending("prepare-run")


@app.command()
def run() -> None:
    """Execute stages 2-4 with a chosen driver."""
    _pending("run")


@app.command()
def assemble() -> None:
    """Validate and assemble a run's result.json."""
    _pending("assemble")


@app.command()
def probe() -> None:
    """Probe each model profile and driver for capability support."""
    _pending("probe")


def main() -> None:
    """Entry point for ``python -m spirit_study``."""
    app()


if __name__ == "__main__":
    main()
