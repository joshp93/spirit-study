"""Command line interface for Spirit Study."""

from __future__ import annotations

import contextlib
import sys
import webbrowser
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from spirit_study import __version__
from spirit_study.config.env import load_settings
from spirit_study.config.registry import load_profiles
from spirit_study.contracts.llm import LLMClient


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


def _select_llm(choice: str, driver: str) -> LLMClient:
    """Return the LLM client for one run.

    Args:
        choice: ``auto``, ``fake`` or ``live``.
        driver: Driver name, used to resolve ``auto``.

    Returns:
        A deterministic fake client or the live OpenAI-compatible client.
    """
    from spirit_study.pipeline.fake import FakeLLM

    if choice == "fake" or (choice == "auto" and driver == "fake"):
        return FakeLLM()
    from spirit_study.llm.openai_compat import OpenAICompatibleClient

    return OpenAICompatibleClient()


def _flag(value: bool | None) -> str:
    """Render a tri-state capability as a short label."""
    if value is None:
        return "-"
    return "yes" if value else "no"


def _short_issue(error: str | None, limit: int = 60) -> str:
    """Flatten and truncate a provider error for a table cell."""
    if not error:
        return ""
    single_line = " ".join(error.split())
    if len(single_line) <= limit:
        return single_line
    return f"{single_line[: limit - 1]}…"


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
def fetch(
    stepbible_only: bool = typer.Option(
        False, "--stepbible-only", help="Skip witnesses and versification."
    ),
) -> None:
    """Download corpus sources into data/raw."""
    from spirit_study.ingest.download import (
        fetch_cntr,
        fetch_dss,
        fetch_stepbible,
        fetch_versification,
    )

    groups = [("STEPBible", fetch_stepbible)]
    if not stepbible_only:
        groups.extend(
            [
                ("CNTR", fetch_cntr),
                ("DSS", fetch_dss),
                ("versification", fetch_versification),
            ]
        )
    total = 0
    for label, fetcher in groups:
        with console.status(f"fetching {label}..."):
            records = fetcher()
        total += len(records)
        console.print(f"{label:<14} {len(records):>4} files")
    console.print(f"[green]downloaded {total} files[/green]")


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
def macula() -> None:
    """Ingest Macula clause trees from downloaded lowfat XML."""
    from spirit_study.config.paths import raw_dir
    from spirit_study.ingest.syntax.macula import ingest_macula
    from spirit_study.store.db import connect

    base = raw_dir() / "macula"
    connection = connect()
    with console.status("parsing Macula..."):
        totals = ingest_macula(connection, base / "greek", base / "hebrew")
    console.print(
        f"tokens: {totals['tokens']:,}  clauses: {totals['clauses']:,}  "
        f"sentences: {totals['sentences']:,}"
    )


@app.command()
def web() -> None:
    """Ingest the World English Bible from USFM."""
    from spirit_study.config.paths import raw_dir
    from spirit_study.ingest.translations.web import ingest_web
    from spirit_study.store.db import connect

    usfm = raw_dir() / "web" / "usfm"
    if not usfm.exists():
        console.print("[red]WEB USFM not found; download eng-web_usfm.zip first[/red]")
        raise typer.Exit(code=1)
    with console.status("parsing WEB..."):
        totals = ingest_web(connect(), usfm)
    console.print(f"files: {totals['files']}  verses: {totals['verses']:,}")


@app.command()
def contexts(
    min_tokens: int = typer.Option(120, "--min-tokens"),
    max_tokens: int = typer.Option(600, "--max-tokens"),
) -> None:
    """Map occurrences to clauses and build clause-unit passages."""
    from spirit_study.context.windows import (
        WindowConfig,
        build_passages,
        map_focus_occurrences,
    )
    from spirit_study.store.db import connect

    connection = connect()
    with console.status("aligning occurrences..."):
        mapped = map_focus_occurrences(connection)
    from spirit_study.context.packing import pack_summary

    config = WindowConfig(min_tokens=min_tokens, max_tokens=max_tokens)
    with console.status("building passages..."):
        stats = build_passages(connection, config)
    console.print(f"alignment: {mapped}")
    console.print(f"passages: {stats}")
    console.print(f"packs: {pack_summary(connection)}")


@app.command()
def ui(
    output: Annotated[Path | None, typer.Option("--output")] = None,
    run: Annotated[list[Path] | None, typer.Option("--run")] = None,
    runs_root: Annotated[Path | None, typer.Option("--runs-root")] = None,
    corpus_only: Annotated[bool, typer.Option("--corpus-only/--no-corpus-only")] = False,
) -> None:
    """Generate a self-contained HTML review of context data and run output."""
    from spirit_study.config.paths import project_root, runs_dir
    from spirit_study.pipeline.prepare import resolve_run_dir
    from spirit_study.report.review import generate_review
    from spirit_study.report.run_review import discover_prepared_runs
    from spirit_study.store.db import connect

    paths: list[Path] = []
    if not corpus_only:
        if run:
            for item in run:
                path = resolve_run_dir(item)
                if not (path / "run.json").exists():
                    console.print(f"[red]no prepared run at {path}[/red]")
                    raise typer.Exit(code=1)
                paths.append(path)
        elif runs_root is not None:
            paths = discover_prepared_runs(runs_root)
        else:
            paths = discover_prepared_runs(runs_dir())
    paths = list(dict.fromkeys(paths))
    output_path = output or project_root() / "reports" / "context-review.html"
    result = generate_review(connect(), output_path, run_paths=paths)

    megabytes = int(result["bytes"]) / 1_048_576
    console.print(
        f"wrote {result['path']} · {result['occurrences']} occurrences · "
        f"{result['passages']} passages · {result['runs']} runs · "
        f"{result['findings']} findings · {result['questions']} questions · "
        f"{result['consultations']} consultations · {megabytes:.1f} MB"
    )
    webbrowser.open(Path(result["path"]).resolve().as_uri())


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
def editions() -> None:
    """Reconstruct per-edition word readings from the TAGNT membership flags."""
    from spirit_study.ingest.stepbible.editions import (
        build_edition_readings,
        edition_summary,
    )
    from spirit_study.store.db import connect

    connection = connect()
    with console.status("reconstructing editions..."):
        stats = build_edition_readings(connection)
    console.print(f"rows: {stats['rows']:,}  verses: {stats['verses']:,}")
    for row in edition_summary(connection):
        console.print(
            f"{row['edition']:<8} present: {row['present']:>4}  "
            f"variant-only: {row['variant_only']:>2}"
        )


@app.command()
def versification() -> None:
    """Load the Copenhagen Alliance English-to-Hebrew versification map."""
    from spirit_study.config.paths import raw_dir
    from spirit_study.ingest.versification import ingest_versification
    from spirit_study.store.db import connect

    directory = raw_dir() / "versification"
    if not (directory / "eng.json").exists():
        console.print("[red]versification data missing; run `ss fetch` first[/red]")
        raise typer.Exit(code=1)
    with console.status("loading versification..."):
        stats = ingest_versification(connect(), directory)
    console.print(f"mappings: {stats['mappings']:,}")


@app.command()
def witnesses(
    min_confidence: float = typer.Option(
        0.5, "--min-confidence", help="Minimum alignment confidence to keep."
    ),
) -> None:
    """Ingest early witnesses, build coverage and align them to the base spine."""
    from spirit_study.config.paths import raw_dir
    from spirit_study.context.witnesses import (
        align_witnesses,
        build_coverage,
        clear_witness_data,
        confidence_histogram,
        ingest_cntr,
        ingest_dss,
        load_variant_verses,
        register_sources,
    )
    from spirit_study.store.db import connect

    connection = connect()
    clear_witness_data(connection)
    register_sources(connection)
    cntr_dir = raw_dir() / "cntr" / "transcriptions"
    dss_dir = raw_dir() / "dss"
    if cntr_dir.exists():
        with console.status("ingesting CNTR transcriptions..."):
            cntr = ingest_cntr(connection, cntr_dir)
        console.print(
            f"CNTR: {cntr['files']} files  {cntr['verses']:,} verses  "
            f"{cntr['tokens']:,} words  {cntr['focus_tokens']:,} focus-verse words"
        )
    else:
        console.print("[yellow]CNTR transcriptions missing; run `ss fetch`[/yellow]")
    if dss_dir.exists():
        with console.status("ingesting Dead Sea Scrolls..."):
            dss = ingest_dss(connection, dss_dir)
        console.print(
            f"DSS: {dss['scrolls']} scrolls  {dss['verses']:,} verses  "
            f"{dss['tokens']:,} words  {dss['focus_tokens']:,} focus-verse words"
        )
    else:
        console.print("[yellow]DSS features missing; run `ss fetch`[/yellow]")
    with console.status("building coverage..."):
        coverage = build_coverage(connection)
    load_variant_verses(connection)
    with console.status("aligning witnesses..."):
        aligned = align_witnesses(connection, min_confidence=min_confidence)
    console.print(f"coverage rows: {coverage['rows']:,}")
    console.print(
        f"alignment: {aligned['aligned']:,} aligned  {aligned['gap']:,} gaps  "
        f"{aligned['excluded']:,} excluded  {aligned['lacuna']:,} lacunae  "
        f"{aligned['not_covered']:,} not covered"
    )
    console.print(
        f"readings: {aligned['agrees']:,} agree  {aligned['variant']:,} variant  "
        f"{aligned['absent']:,} absent  {aligned['unknown']:,} unknown"
    )
    for row in confidence_histogram(connection):
        console.print(f"  confidence {row['band']}: {row['n']:,}")


@app.command()
def coverage(
    book: str | None = typer.Option(None, "--book", help="Restrict to one book."),
) -> None:
    """Print witness coverage totals and alignment outcomes."""
    from spirit_study.context.witnesses import (
        confidence_histogram,
        coverage_summary,
        witness_summary,
    )
    from spirit_study.store.db import connect

    connection = connect()
    rows = coverage_summary(connection)
    if book:
        rows = [row for row in rows if row["book"] == book]
    console.print("coverage by book:")
    for row in rows:
        console.print(
            f"{row['book']:<5} witnesses: {row['witnesses']:>4}  "
            f"present: {row['present']:>6}  lacunose: {row['lacunose']:>6}  "
            f"absent: {row['absent']:>4}"
        )
    console.print("confidence:")
    for row in confidence_histogram(connection):
        console.print(f"  {row['band']}: {row['n']:,}")
    console.print("witnesses:")
    for row in witness_summary(connection):
        console.print(
            f"{row['id']:<22} verses: {row['verses']:>6}  agrees: {row['agrees']:>5}  "
            f"variant: {row['variant']:>4}  excluded: {row['excluded']:>3}"
        )


@app.command()
def prepare_run(
    out: Annotated[Path | None, typer.Option("--out")] = None,
    run_id: Annotated[str | None, typer.Option("--run-id")] = None,
    spec_path: Annotated[Path | None, typer.Option("--spec")] = None,
    token_budget: int = typer.Option(20_000, "--token-budget"),
    seed: int = typer.Option(0, "--seed"),
    approve: bool = typer.Option(False, "--approve", help="Approve the scope."),
    force: bool = typer.Option(False, "--force", help="Replace an existing run directory."),
) -> None:
    """Prepare a frozen run directory from an approved lexeme spec."""
    import json
    import shutil
    import sqlite3

    import yaml

    from spirit_study.config.paths import runs_dir
    from spirit_study.contracts.lexeme import LexemeSpec
    from spirit_study.pipeline.prepare import (
        approve as approve_spec,
    )
    from spirit_study.pipeline.prepare import (
        default_spec,
        spec_hash,
    )
    from spirit_study.pipeline.prepare import (
        prepare_run as build_run,
    )
    from spirit_study.store.db import connect

    if spec_path is not None:
        text = spec_path.read_text(encoding="utf-8")
        data = (
            yaml.safe_load(text)
            if spec_path.suffix.lower() in {".yaml", ".yml"}
            else json.loads(text)
        )
        spec = LexemeSpec.model_validate(data)
    else:
        spec = default_spec(approved=approve)
    if approve and not spec.approved_by_human:
        spec = approve_spec(spec)
    if not spec.approved_by_human:
        console.print("[red]scope not approved; rerun with --approve[/red]")
        raise typer.Exit(code=1)

    target = out or runs_dir() / (run_id or f"spirit-v1-{spec_hash(spec)[:8]}")
    if target.exists():
        if not target.is_dir():
            console.print(f"[red]{target} is not a directory[/red]")
            raise typer.Exit(code=1)
        if any(target.iterdir()):
            if not force:
                console.print(f"[red]{target} already exists; pass --force to replace it[/red]")
                raise typer.Exit(code=1)
            shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)

    connection = connect()
    try:
        connection.execute("SELECT 1 FROM passage LIMIT 1")
    except sqlite3.OperationalError:
        console.print("[red]passage table missing; run `ss contexts` first[/red]")
        raise typer.Exit(code=1) from None

    with console.status("preparing run..."):
        manifest = build_run(
            connection,
            target,
            spec,
            token_budget=token_budget,
            seed=seed,
        )
    console.print(f"run: {manifest.run_id}")
    console.print(f"path: {target}")
    console.print(
        f"packs: {len(manifest.packs)}  occurrences: {manifest.occurrence_count}  "
        f"spec: {manifest.spec_hash[:12]}  packs-hash: {manifest.packs_hash[:12]}"
    )
    console.print(f"prompts: {len(manifest.prompts)}")
    largest_prompt = max((pack.prompt_chars for pack in manifest.packs), default=0)
    console.print(f"largest analyst payload: {largest_prompt:,} chars")


@app.command()
def run(
    driver: str = typer.Option("fake", "--driver"),
    run_id: str = typer.Option(..., "--run"),
    llm: str = typer.Option("auto", "--llm", help="Model client: auto, fake or live."),
    consult: bool = typer.Option(
        False, "--consult/--no-consult", help="Wait for consultation answers."
    ),
    consult_deadline: float = typer.Option(
        0.0, "--consult-deadline", help="Seconds to wait for consultations."
    ),
    force: bool = typer.Option(
        False, "--force", help="Clear the blackboard and replace result.json."
    ),
    trace: bool = typer.Option(
        False, "--trace/--no-trace", help="Stream model output and stage events."
    ),
) -> None:
    """Execute stages 2-4 with a chosen driver."""
    import asyncio

    from spirit_study.blackboard.store import Blackboard
    from spirit_study.budget.ledger import BudgetExceeded
    from spirit_study.config.paths import database_path
    from spirit_study.contracts.driver import DriverContext
    from spirit_study.drivers.registry import get_driver
    from spirit_study.llm.openai_compat import ProviderError, ProviderRefusedError
    from spirit_study.pipeline.assemble import result_content_hash, write_result
    from spirit_study.pipeline.prepare import load_run, resolve_run_dir
    from spirit_study.pipeline.prompts import PromptRegistry

    if llm not in {"auto", "fake", "live"}:
        console.print("[red]--llm must be auto, fake or live[/red]")
        raise typer.Exit(code=1)
    try:
        runner = get_driver(driver)
    except (KeyError, NotImplementedError) as exc:
        message = exc.args[0] if exc.args else str(exc)
        console.print(f"[red]{message}[/red]")
        raise typer.Exit(code=1) from None

    run_dir = resolve_run_dir(run_id)
    if not (run_dir / "run.json").exists():
        console.print(f"[red]no prepared run at {run_dir}[/red]")
        raise typer.Exit(code=1)
    result_path = run_dir / "result.json"
    if result_path.exists() and not force:
        console.print(f"[red]{result_path} already exists; pass --force to rerun[/red]")
        raise typer.Exit(code=1)

    deadline = consult_deadline if consult_deadline > 0 else (60.0 if consult else 0.0)
    manifest, packs = load_run(run_dir)
    events = None
    if trace:
        from spirit_study.report.events import EventLog

        events = EventLog(run_dir / "events.jsonl", echo=True)
        events.emit(
            "run_start",
            run_id=manifest.run_id,
            driver=driver,
            llm=llm,
        )
    prompts = PromptRegistry(run_dir / "prompts")
    blackboard = Blackboard(run_dir / "blackboard.sqlite", run_id=manifest.run_id)
    if force:
        blackboard.reset()
    context = DriverContext(
        run_id=manifest.run_id,
        run_dir=run_dir,
        spec=manifest.spec,
        blackboard_path=run_dir / "blackboard.sqlite",
        packs=packs,
        prompts=prompts,
        llm=_select_llm(llm, driver),
        blackboard=blackboard,
        seed=manifest.seed,
        consult_deadline_seconds=deadline,
        events=events,
    )
    try:
        if trace:
            result = asyncio.run(runner.run(context))
        else:
            with console.status(f"running driver {driver}..."):
                result = asyncio.run(runner.run(context))
    except ProviderRefusedError as exc:
        if events is not None:
            events.emit("run_error", error=str(exc))
            events.close()
        console.print(f"[red]{exc}[/red]")
        console.print(
            "[yellow]The blackboard is preserved; rerun with --force once the "
            "account has budget.[/yellow]"
        )
        raise typer.Exit(code=2) from None
    except BudgetExceeded as exc:
        if events is not None:
            events.emit("run_error", error=str(exc))
            events.close()
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from None
    except ProviderError as exc:
        if events is not None:
            events.emit("run_error", error=str(exc))
            events.close()
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    if events is not None:
        events.emit(
            "run_end",
            calls=result.usage_total.calls,
            cost=result.usage_total.estimated_cost_usd,
        )
        events.close()
    write_result(result, result_path)
    blackboard.close()
    console.print(
        f"definitions: {len(result.definitions)}  verification rounds: "
        f"{len(result.verification_rounds)}  calls: {result.usage_total.calls}"
    )
    console.print(f"content hash: {result_content_hash(result)[:16]}")
    console.print(f"result: {result_path}")
    console.print(f"corpus db: {database_path()}")


@app.command()
def watch(
    run_id: str = typer.Option(..., "--run"),
    follow: bool = typer.Option(True, "--follow/--no-follow"),
    from_start: bool = typer.Option(True, "--from-start/--no-from-start"),
    tail: int = typer.Option(0, "--tail", help="Print the last N events before following."),
) -> None:
    """Follow a run's live event stream."""
    from spirit_study.pipeline.prepare import resolve_run_dir
    from spirit_study.report.events import tail_events

    run_dir = resolve_run_dir(run_id)
    if not (run_dir / "run.json").exists():
        console.print(f"[red]no prepared run at {run_dir}; prepare the run first[/red]")
        raise typer.Exit(code=1)
    path = run_dir / "events.jsonl"
    console.print(f"[dim]watching {path}[/dim]")
    with contextlib.suppress(KeyboardInterrupt):
        tail_events(path, follow=follow, from_start=from_start, tail=tail)


@app.command()
def study(
    out: Annotated[Path, typer.Option("--out")] = Path("runs/study-01"),
    driver: str = typer.Option("scripted", "--driver"),
    llm: str = typer.Option("live", "--llm"),
    consult: bool = typer.Option(False, "--consult/--no-consult"),
    consult_runner: str = typer.Option("ag2", "--consult-runner"),
    panel_runner: str = typer.Option("ag2", "--panel-runner"),
    thesis_llm: str = typer.Option("live", "--thesis-llm"),
    token_budget: int = typer.Option(20_000, "--token-budget"),
    consult_deadline: float = typer.Option(300.0, "--consult-deadline"),
    max_rounds: int = typer.Option(2, "--max-rounds"),
    force: bool = typer.Option(False, "--force/--no-force"),
    no_ui: bool = typer.Option(False, "--no-ui/--ui"),
) -> None:
    """Prepare, run, assemble, panel, write the thesis and open the review UI."""
    import asyncio
    import shutil
    import threading

    from spirit_study.blackboard.store import Blackboard
    from spirit_study.budget.ledger import BudgetExceeded
    from spirit_study.config.paths import project_root
    from spirit_study.consult.ag2_panel import AG2PanelRunner
    from spirit_study.consult.fake_panel import FakePanelRunner
    from spirit_study.consult.final_panel import (
        AG2FinalPanelRunner,
        FakeFinalPanelRunner,
    )
    from spirit_study.consult.policy import ConsultationPolicy
    from spirit_study.consult.service import ConsultationService
    from spirit_study.contracts.driver import DriverContext
    from spirit_study.drivers.registry import get_driver
    from spirit_study.llm.openai_compat import (
        OpenAICompatibleClient,
        ProviderError,
        ProviderRefusedError,
    )
    from spirit_study.pipeline.assemble import (
        validate_result,
        write_result,
    )
    from spirit_study.pipeline.audit import audit_run
    from spirit_study.pipeline.fake import FakeLLM
    from spirit_study.pipeline.panel import run_panel
    from spirit_study.pipeline.prepare import (
        default_spec,
        load_run,
        prepare_run,
    )
    from spirit_study.pipeline.prompts import PromptRegistry
    from spirit_study.pipeline.thesis import generate_thesis, publish_thesis
    from spirit_study.report.events import EventLog
    from spirit_study.report.review import generate_review
    from spirit_study.store.db import connect

    if llm not in {"live", "fake"}:
        console.print("[red]--llm must be live or fake[/red]")
        raise typer.Exit(code=1)
    if thesis_llm not in {"live", "fake"}:
        console.print("[red]--thesis-llm must be live or fake[/red]")
        raise typer.Exit(code=1)
    if consult_runner not in {"ag2", "fake"}:
        console.print("[red]--consult-runner must be ag2 or fake[/red]")
        raise typer.Exit(code=1)
    if panel_runner not in {"ag2", "fake", "none"}:
        console.print("[red]--panel-runner must be ag2, fake or none[/red]")
        raise typer.Exit(code=1)

    def require_ag2(label: str) -> None:
        try:
            import autogen  # noqa: F401
        except ImportError:
            console.print(
                f"[red]{label} requires AG2 Classic. Run with Python 3.13 and "
                "the ag2 extra, or choose a fake runner.[/red]"
            )
            raise typer.Exit(code=1) from None

    if consult and consult_runner == "ag2":
        require_ag2("--consult --consult-runner ag2")
    if panel_runner == "ag2":
        require_ag2("--panel-runner ag2")

    out = Path(out)
    if out.exists() and not force:
        console.print(f"[red]{out} already exists; pass --force[/red]")
        raise typer.Exit(code=1)
    if force and out.exists():
        shutil.rmtree(out)

    connection = connect()
    try:
        prepare_run(
            connection,
            out,
            default_spec(approved=True),
            token_budget=token_budget,
        )
    finally:
        connection.close()
    manifest, packs = load_run(out)
    events = EventLog(out / "events.jsonl", echo=True)
    events.emit(
        "run_start",
        run_id=manifest.run_id,
        driver=driver,
        llm=llm,
        consult=consult,
    )
    blackboard = Blackboard(out / "blackboard.sqlite", run_id=manifest.run_id)
    client = FakeLLM() if llm == "fake" else OpenAICompatibleClient()
    context = DriverContext(
        run_id=manifest.run_id,
        run_dir=out,
        spec=manifest.spec,
        blackboard_path=out / "blackboard.sqlite",
        packs=packs,
        prompts=PromptRegistry(out / "prompts"),
        llm=client,
        blackboard=blackboard,
        seed=manifest.seed,
        consult_deadline_seconds=consult_deadline if consult else 0.0,
        events=events,
    )
    stop_event: threading.Event | None = None
    consult_thread: threading.Thread | None = None
    if consult:
        panel = AG2PanelRunner(events=events) if consult_runner == "ag2" else FakePanelRunner()
        service = ConsultationService(
            blackboard,
            panel,
            ConsultationPolicy(),
            panel_runner=consult_runner,
            events=events,
        )
        stop_event = threading.Event()
        consult_thread = threading.Thread(
            target=service.run_until_idle,
            kwargs={
                "max_seconds": max(consult_deadline * 4, 900.0),
                "idle_seconds": 5.0,
                "poll_seconds": 0.5,
                "stop_event": stop_event,
            },
            daemon=True,
        )
        consult_thread.start()

    if llm == "fake":
        console.print("[yellow]fake analyst/synthesis models: this is a mechanics run[/yellow]")
    if consult and consult_runner == "fake":
        console.print("[yellow]fake consultation panel: transcripts are fixtures[/yellow]")
    if panel_runner == "fake":
        console.print("[yellow]fake final panel: its review is a fixture[/yellow]")
    try:
        if driver == "scripted":
            from spirit_study.drivers.scripted_driver.runner import ScriptedDriver

            runner = ScriptedDriver(max_rounds=max_rounds)
        else:
            runner = get_driver(driver)
        try:
            result = asyncio.run(runner.run(context))
        finally:
            if stop_event is not None:
                stop_event.set()
            if consult_thread is not None:
                consult_thread.join(timeout=consult_deadline + 120)
                if consult_thread.is_alive():
                    console.print(
                        "[yellow]consultation sidecar is still running; continuing[/yellow]"
                    )
    except ProviderRefusedError as exc:
        events.emit("run_error", error=str(exc))
        events.close()
        blackboard.close()
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from None
    except BudgetExceeded as exc:
        events.emit("run_error", error=str(exc))
        events.close()
        blackboard.close()
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from None
    except ProviderError as exc:
        events.emit("run_error", error=str(exc))
        events.close()
        blackboard.close()
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None

    write_result(result, out / "result.json")
    connection = connect()
    errors = validate_result(result, connection, blackboard)
    connection.close()
    blackboard.close()
    if errors:
        events.emit("run_error", error="; ".join(errors))
        events.close()
        for error in errors:
            console.print(f"[red]{error}[/red]")
        raise typer.Exit(code=1)
    events.emit(
        "run_end",
        calls=result.usage_total.calls,
        cost=result.usage_total.estimated_cost_usd,
    )

    definition = result.definitions[-1]
    if panel_runner != "none":
        panel_impl = (
            AG2FinalPanelRunner(events=events) if panel_runner == "ag2" else FakeFinalPanelRunner()
        )
        events.emit(
            "panel_start",
            panel="final",
            definition_id=definition.definition_id,
        )
        try:
            review = run_panel(out, panel_impl)
        except Exception as exc:  # noqa: BLE001 - the run is still usable
            console.print(f"[yellow]final panel failed: {exc}[/yellow]")
        else:
            events.emit(
                "panel_end",
                panel="final",
                verdict=review.verdict,
                confidence=review.confidence,
            )

    thesis_client = FakeLLM() if thesis_llm == "fake" else OpenAICompatibleClient()
    thesis = None
    thesis_failed = False
    try:
        thesis = generate_thesis(out, thesis_client, force=True, events=events)
    except Exception as exc:  # noqa: BLE001 - still show the run
        thesis_failed = True
        events.emit("thesis_error", error=str(exc))
        console.print(f"[red]thesis failed: {exc}[/red]")
    report = audit_run(out)
    snapshot = publish_thesis(out) if thesis is not None else None
    for check in report.checks:
        console.print(f"[green]ok[/green] {check}")
    for error in report.errors:
        console.print(f"[red]error[/red] {error}")
    page = project_root() / "reports" / f"{out.name}.html"
    connection = connect()
    generate_review(connection, page, run_paths=[out])
    connection.close()
    events.close()
    claim_count = len(thesis.thesis.claims) if thesis is not None else 0
    console.print(
        f"definition: {definition.definition_id} · "
        f"thesis claims: {claim_count} · "
        f"calls: {result.usage_total.calls} · "
        f"cost: ${result.usage_total.estimated_cost_usd:.4f}"
    )
    console.print(f"result: {out / 'result.json'}")
    console.print(f"thesis: {out / 'thesis.md'}")
    if snapshot is not None:
        console.print(f"snapshot: {snapshot}")
    console.print(f"review: {page}")
    if not no_ui:
        webbrowser.open(page.resolve().as_uri())
    if thesis_failed or not report.valid:
        raise typer.Exit(code=1)


@app.command()
def assemble(
    run_id: str = typer.Option(..., "--run"),
) -> None:
    """Validate a run's result.json against the corpus and blackboard."""
    from spirit_study.blackboard.store import Blackboard
    from spirit_study.pipeline.assemble import load_result, validate_result
    from spirit_study.pipeline.prepare import load_run, resolve_run_dir
    from spirit_study.store.db import connect

    run_dir = resolve_run_dir(run_id)
    result_path = run_dir / "result.json"
    if not result_path.exists():
        console.print(f"[red]no result.json at {result_path}[/red]")
        raise typer.Exit(code=1)
    manifest, _packs = load_run(run_dir)
    result = load_result(result_path)
    blackboard = Blackboard(run_dir / "blackboard.sqlite", run_id=manifest.run_id)
    connection = connect()
    errors = validate_result(result, connection, blackboard)
    blackboard.close()
    if result.run_id != manifest.run_id:
        errors.append(f"result run_id {result.run_id} does not match manifest {manifest.run_id}")
    if result.spec.content_hash != manifest.spec.content_hash:
        errors.append("result spec hash does not match the prepared run")
    if errors:
        for error in errors:
            console.print(f"[red]{error}[/red]")
        raise typer.Exit(code=1)
    console.print("[green]result.json is valid[/green]")


@app.command()
def ask(
    run_id: str = typer.Option(..., "--run"),
    question: str | None = typer.Option(None, "--question"),
    complexity: str = typer.Option("high", "--complexity"),
    why: str = typer.Option("Human-raised question.", "--why"),
    evidence: Annotated[list[str] | None, typer.Option("--evidence")] = None,
    disagreement: bool = typer.Option(False, "--disagreement"),
    answer_entry: str | None = typer.Option(None, "--answer-entry"),
    conclusion: str | None = typer.Option(None, "--conclusion"),
    confidence: str = typer.Option("medium", "--confidence"),
) -> None:
    """Raise a question, or answer one, on a run's blackboard."""
    from uuid import uuid4

    from spirit_study.blackboard.store import Blackboard
    from spirit_study.contracts.blackboard import Question
    from spirit_study.contracts.consultation import Consultation
    from spirit_study.contracts.finding import EvidenceRef
    from spirit_study.pipeline.prepare import load_run, resolve_run_dir

    if complexity not in {"low", "medium", "high"}:
        console.print("[red]--complexity must be low, medium or high[/red]")
        raise typer.Exit(code=1)
    if confidence not in {"low", "medium", "high"}:
        console.print("[red]--confidence must be low, medium or high[/red]")
        raise typer.Exit(code=1)

    run_dir = resolve_run_dir(run_id)
    manifest, _packs = load_run(run_dir)
    blackboard = Blackboard(run_dir / "blackboard.sqlite", run_id=manifest.run_id)
    if answer_entry is not None:
        if not conclusion:
            console.print("[red]--answer-entry requires --conclusion[/red]")
            blackboard.close()
            raise typer.Exit(code=1)
        entry = blackboard.get(answer_entry)
        if entry is None or entry.kind != "question":
            console.print(f"[red]no question entry {answer_entry}[/red]")
            blackboard.close()
            raise typer.Exit(code=1)
        question_id = str(entry.payload.get("question_id", answer_entry))
        consultation = Consultation(
            consultation_id=f"consultation:human:{question_id}",
            question_id=question_id,
            participants=["human"],
            model_profiles=["human"],
            panel_runner="human",
            transcript=[],
            conclusion=conclusion,
            confidence=confidence,  # type: ignore[arg-type]
            dissent=[],
        )
        consultation_entry = blackboard.add(
            consultation.consultation_id,
            "consultation",
            "human",
            consultation.model_dump(mode="json"),
            parent_id=entry.entry_id,
            model_profile="human",
        )
        blackboard.resolve(consultation_entry.entry_id, {})
        blackboard.resolve(
            entry.entry_id,
            {"consultation_entry_id": consultation_entry.entry_id},
        )
        console.print(f"answered {entry.entry_id}")
        blackboard.close()
        return

    if not question:
        console.print("[red]provide --question, or --answer-entry with --conclusion[/red]")
        blackboard.close()
        raise typer.Exit(code=1)
    question_id = f"human-{uuid4().hex[:12]}"
    payload = Question(
        question_id=question_id,
        complexity=complexity,  # type: ignore[arg-type]
        why_it_matters=why,
        evidence_refs=[EvidenceRef(kind="occurrence", ref=ref) for ref in (evidence or [])],
        confidence=confidence,  # type: ignore[arg-type]
        disagreement=disagreement,
    )
    entry = blackboard.add(
        f"question:{question_id}",
        "question",
        "human",
        payload.model_dump(mode="json"),
    )
    blackboard.close()
    console.print(f"question: {entry.entry_id}")


consult_app = typer.Typer(
    help="Consultation service and question lifecycle.",
    no_args_is_help=True,
)
app.add_typer(consult_app, name="consult")


@consult_app.command("serve")
def consult_serve(
    run_id: str = typer.Option(..., "--run"),
    runner: str = typer.Option("ag2", "--runner"),
    max_questions: int = typer.Option(5, "--max-questions"),
    max_turns: int = typer.Option(6, "--max-turns"),
    max_tokens: int = typer.Option(4000, "--max-tokens"),
    lease_seconds: int = typer.Option(120, "--lease-seconds"),
    max_seconds: float = typer.Option(300.0, "--max-seconds"),
    idle_seconds: float = typer.Option(5.0, "--idle-seconds"),
    poll_seconds: float = typer.Option(0.5, "--poll-seconds"),
    trace: bool = typer.Option(False, "--trace/--no-trace"),
) -> None:
    """Poll a run's blackboard and answer eligible questions with the panel."""
    from spirit_study.blackboard.store import Blackboard
    from spirit_study.consult.ag2_panel import AG2PanelRunner
    from spirit_study.consult.fake_panel import FakePanelRunner
    from spirit_study.consult.policy import ConsultationPolicy
    from spirit_study.consult.service import ConsultationService
    from spirit_study.pipeline.prepare import load_run, resolve_run_dir

    run_dir = resolve_run_dir(run_id)
    manifest, _packs = load_run(run_dir)
    events = None
    if trace:
        from spirit_study.report.events import EventLog

        events = EventLog(run_dir / "events.jsonl", echo=True)
    if runner == "fake":
        panel = FakePanelRunner()
    elif runner == "ag2":
        try:
            import autogen  # noqa: F401
        except ImportError:
            console.print(
                "[red]AG2 Classic is not installed. Run with Python 3.13 and the "
                "ag2 extra: uv run --python 3.13 --extra ag2 ss consult serve ...[/red]"
            )
            raise typer.Exit(code=1) from None
        panel = AG2PanelRunner(events=events)
    else:
        console.print("[red]--runner must be ag2 or fake[/red]")
        raise typer.Exit(code=1)

    policy = ConsultationPolicy(
        max_questions_per_run=max_questions,
        max_turns=max_turns,
        max_tokens=max_tokens,
        lease_seconds=lease_seconds,
    )
    blackboard = Blackboard(run_dir / "blackboard.sqlite", run_id=manifest.run_id)
    service = ConsultationService(
        blackboard,
        panel,
        policy,
        panel_runner=runner,
        events=events,
    )
    with console.status("consulting..."):
        outcomes = service.run_until_idle(
            max_seconds=max_seconds,
            idle_seconds=idle_seconds,
            poll_seconds=poll_seconds,
        )
    blackboard.close()
    if events is not None:
        events.close()
    console.print(f"consultations: {len(outcomes)}")
    for outcome in outcomes:
        question_id = outcome.question_entry.payload.get("question_id", "")
        console.print(f"{question_id}: {outcome.result.conclusion} ({outcome.result.confidence})")


mcp_app = typer.Typer(
    help="MCP server for corpus and blackboard tools.",
    no_args_is_help=True,
)
app.add_typer(mcp_app, name="mcp")


@mcp_app.command("serve")
def mcp_serve(
    run_id: str = typer.Option(..., "--run"),
    transport: str = typer.Option("stdio", "--transport"),
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8766, "--port"),
    db: Annotated[Path | None, typer.Option("--db")] = None,
) -> None:
    """Serve corpus queries and blackboard read/write over MCP."""
    from spirit_study.blackboard.store import Blackboard
    from spirit_study.config.paths import database_path
    from spirit_study.mcp.server import McpService, serve_http, serve_stdio
    from spirit_study.pipeline.prepare import resolve_run_dir

    run_dir = resolve_run_dir(run_id)
    blackboard = Blackboard(run_dir / "blackboard.sqlite", run_id=run_dir.name)
    service = McpService(db or database_path(), blackboard)
    if transport == "stdio":
        serve_stdio(service)
    elif transport == "http":
        console.print(f"serving MCP on http://{host}:{port}/mcp")
        serve_http(service, host, port)
    else:
        console.print("[red]--transport must be stdio or http[/red]")
        raise typer.Exit(code=1)


@app.command()
def compare(
    root: Annotated[Path | None, typer.Option("--root")] = None,
    out: Annotated[Path | None, typer.Option("--out")] = None,
    json_out: Annotated[Path | None, typer.Option("--json-out")] = None,
) -> None:
    """Compare completed runs across drivers."""
    from rich.markdown import Markdown

    from spirit_study.report.compare import (
        build_report,
        render_markdown,
        write_json_report,
        write_markdown_report,
    )

    root_path = root or Path("runs/compare")
    out_path = out or Path("reports/comparison.md")
    report = build_report(root_path)
    if not report.drivers:
        console.print(f"[red]no completed runs under {root_path}[/red]")
        raise typer.Exit(code=1)
    write_markdown_report(report, out_path)
    if json_out is not None:
        write_json_report(report, json_out)
    console.print(Markdown(render_markdown(report)))
    console.print(f"report: {out_path}")
    if json_out is not None:
        console.print(f"json: {json_out}")


@app.command()
def findings(
    run_id: Annotated[str | None, typer.Option("--run")] = None,
    root: Annotated[Path | None, typer.Option("--root")] = None,
    driver: Annotated[str | None, typer.Option("--driver")] = None,
    out: Annotated[Path | None, typer.Option("--out")] = None,
    json_out: Annotated[Path | None, typer.Option("--json-out")] = None,
) -> None:
    """Render raw analyst findings against the final validated conclusion."""
    from spirit_study.drivers.registry import DRIVER_NAMES
    from spirit_study.pipeline.prepare import resolve_run_dir
    from spirit_study.report.findings import (
        discover_finding_runs,
        load_run_findings,
        write_json_report,
        write_markdown_report,
    )

    if bool(run_id) == bool(root):
        console.print("[red]pass exactly one of --run or --root[/red]")
        raise typer.Exit(code=1)
    paths = (
        [resolve_run_dir(run_id)] if run_id is not None else discover_finding_runs(root)  # type: ignore[arg-type]
    )
    runs = [load_run_findings(path) for path in paths]
    if driver is not None:
        runs = [run for run in runs if run.driver == driver]
    if not runs:
        console.print("[red]no complete runs found[/red]")
        raise typer.Exit(code=1)
    if out is None and run_id is not None:
        parent = paths[0].parent.name
        slug = f"{parent}-{paths[0].name}" if parent in DRIVER_NAMES else paths[0].name
        out = Path("reports") / f"findings-{slug}.md"
    out_path = out or Path("reports/findings.md")
    write_markdown_report(runs, out_path)
    if json_out is not None:
        write_json_report(runs, json_out)
    total_findings = sum(len(run.findings) for run in runs)
    console.print(f"runs: {len(runs)}  raw findings: {total_findings}")
    for run in runs:
        definition_id = run.definition.definition_id if run.definition is not None else "—"
        console.print(f"{run.path}: findings={len(run.findings)} definition={definition_id}")
    console.print(f"report: {out_path}")
    if json_out is not None:
        console.print(f"json: {json_out}")


@app.command()
def panel(
    run_id: str = typer.Option(..., "--run"),
    runner: str = typer.Option("fake", "--runner"),
    max_turns: int = typer.Option(8, "--max-turns"),
    max_tokens: int = typer.Option(4000, "--max-tokens"),
    force: bool = typer.Option(False, "--force/--no-force"),
    trace: bool = typer.Option(False, "--trace/--no-trace"),
) -> None:
    """Review the final definition with the cross-family final panel."""
    from spirit_study.consult.final_panel import (
        AG2FinalPanelRunner,
        FakeFinalPanelRunner,
    )
    from spirit_study.pipeline.panel import run_panel
    from spirit_study.pipeline.prepare import resolve_run_dir

    run_dir = resolve_run_dir(run_id)
    target = run_dir / "panel.json"
    if target.exists() and not force:
        console.print(f"[red]{target} already exists; pass --force[/red]")
        raise typer.Exit(code=1)
    events = None
    if trace:
        from spirit_study.report.events import EventLog

        events = EventLog(run_dir / "events.jsonl", echo=True)
    if runner == "fake":
        panel_runner = FakeFinalPanelRunner()
    elif runner == "ag2":
        try:
            import autogen  # noqa: F401
        except ImportError:
            console.print(
                "[red]AG2 Classic is not installed. Run with Python 3.13 and the "
                "ag2 extra: uv run --python 3.13 --extra ag2 ss panel ...[/red]"
            )
            raise typer.Exit(code=1) from None
        panel_runner = AG2FinalPanelRunner(events=events)
    else:
        console.print("[red]--runner must be fake or ag2[/red]")
        raise typer.Exit(code=1)
    if events is not None:
        events.emit("panel_start", definition_id="", panel="final")
    with console.status("reviewing the definition..."):
        review = run_panel(
            run_dir,
            panel_runner,
            max_turns=max_turns,
            max_tokens=max_tokens,
        )
    if events is not None:
        events.emit(
            "panel_end",
            verdict=review.verdict,
            confidence=review.confidence,
            panel="final",
        )
        events.close()
    console.print(
        f"panel: {review.verdict} ({review.confidence}) · "
        f"{len(review.concerns)} concerns · {len(review.dissent)} dissent"
    )
    console.print(f"panel review: {target}")


@app.command()
def thesis(
    run_id: str = typer.Option(..., "--run"),
    llm: str = typer.Option("live", "--llm"),
    force: bool = typer.Option(False, "--force/--no-force"),
    trace: bool = typer.Option(False, "--trace/--no-trace"),
    publish: bool = typer.Option(True, "--publish/--no-publish"),
) -> None:
    """Write the auditable thesis for a completed run."""
    from spirit_study.pipeline.fake import FakeLLM
    from spirit_study.pipeline.prepare import resolve_run_dir
    from spirit_study.pipeline.thesis import generate_thesis, publish_thesis

    if llm not in {"fake", "live"}:
        console.print("[red]--llm must be fake or live[/red]")
        raise typer.Exit(code=1)
    run_dir = resolve_run_dir(run_id)
    if not (run_dir / "result.json").exists():
        console.print(f"[red]no result.json at {run_dir}[/red]")
        raise typer.Exit(code=1)
    events = None
    if trace:
        from spirit_study.report.events import EventLog

        events = EventLog(run_dir / "events.jsonl", echo=True)
    if llm == "fake":
        client = FakeLLM()
    else:
        from spirit_study.llm.openai_compat import OpenAICompatibleClient

        client = OpenAICompatibleClient()
    try:
        record = generate_thesis(run_dir, client, force=force, events=events)
    except FileExistsError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    finally:
        if events is not None:
            events.close()
    console.print(
        f"thesis: {len(record.thesis.claims)} claims · "
        f"{len(record.thesis.sections)} sections · "
        f"model {record.model_profile or 'unknown'}"
    )
    console.print(f"thesis: {run_dir / 'thesis.md'}")
    console.print(f"json: {run_dir / 'thesis.json'}")
    if publish:
        snapshot = publish_thesis(run_dir)
        console.print(f"snapshot: {snapshot}")


@app.command()
def audit(run_id: str = typer.Option(..., "--run")) -> None:
    """Audit the result, final panel and thesis for traceability."""
    from spirit_study.pipeline.audit import audit_run
    from spirit_study.pipeline.prepare import resolve_run_dir

    report = audit_run(resolve_run_dir(run_id))
    for check in report.checks:
        console.print(f"[green]ok[/green] {check}")
    for error in report.errors:
        console.print(f"[red]error[/red] {error}")
    console.print(
        f"{'valid' if report.valid else 'invalid'}: {len(report.errors)} errors · {report.run_id}"
    )
    if not report.valid:
        raise typer.Exit(code=1)


@app.command()
def probe(
    all_profiles: bool = typer.Option(False, "--all", help="Probe every configured profile."),
    profile_names: Annotated[list[str] | None, typer.Option("--profile")] = None,
    full: bool = typer.Option(False, "--full", help="Also probe tool calling and streaming."),
    out: Annotated[Path | None, typer.Option("--out")] = None,
) -> None:
    """Probe model endpoints and write the capability matrix."""
    from rich.table import Table

    from spirit_study.budget.probe import probe_all, write_matrix

    profiles = load_profiles()
    names = sorted(profiles) if all_profiles else list(profile_names or [])
    if not names:
        console.print("[red]pass --all or at least one --profile[/red]")
        raise typer.Exit(code=1)
    unknown = [name for name in names if name not in profiles]
    if unknown:
        console.print(f"[red]unknown profile(s): {', '.join(unknown)}[/red]")
        raise typer.Exit(code=1)

    matrix = probe_all(names, profiles=profiles, full=full)
    table = Table(title="Capability matrix")
    table.add_column("Profile")
    table.add_column("Model")
    table.add_column("Chat")
    table.add_column("JSON")
    table.add_column("Seed")
    table.add_column("Tools")
    table.add_column("Stream")
    table.add_column("Latency")
    table.add_column("Issue")
    for item in matrix.profiles:
        table.add_row(
            item.profile,
            item.model,
            "yes" if item.chat_completions else "no",
            _flag(item.json_mode),
            _flag(item.seed),
            _flag(item.tool_calling),
            _flag(item.streaming),
            f"{item.latency_ms} ms" if item.latency_ms is not None else "-",
            _short_issue(item.error),
        )
    console.print(table)
    output_path = out or Path("reports/capability-matrix.json")
    write_matrix(matrix, output_path)
    console.print(f"matrix: {output_path}")


def main() -> None:
    """Entry point for ``python -m spirit_study``."""
    app()


if __name__ == "__main__":
    main()
