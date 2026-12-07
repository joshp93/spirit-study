"""Compare study runs across drivers."""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from spirit_study.contracts.result import StudyResult
from spirit_study.contracts.run import RunManifest
from spirit_study.pipeline.assemble import load_result
from spirit_study.pipeline.prepare import content_hash


@dataclass(frozen=True)
class RunRecord:
    """One completed run loaded from disk."""

    driver: str
    path: Path
    manifest: RunManifest
    result: StudyResult
    wall_seconds: float
    stage_seconds: dict[str, float]
    content_hash: str


@dataclass(frozen=True)
class DriverSummary:
    """Median and spread metrics for one driver."""

    driver: str
    runs: int
    content_hashes: tuple[str, ...]
    median_wall_seconds: float
    min_wall_seconds: float
    max_wall_seconds: float
    median_calls: float
    median_input_tokens: float
    median_output_tokens: float
    median_cost_usd: float
    median_verification_rounds: float
    median_stage_seconds: dict[str, float]


@dataclass(frozen=True)
class ComparisonReport:
    """A cross-driver comparison built from completed runs."""

    generated_at: str
    root: str
    spec_hashes: tuple[str, ...]
    packs_hashes: tuple[str, ...]
    drivers: tuple[DriverSummary, ...]
    content_identical: bool
    notes: tuple[str, ...]


def research_content_hash(result: StudyResult) -> str:
    """Hash research content, excluding run identity, driver, timings and context IDs."""
    payload = result.model_dump(
        mode="json", exclude={"run_id", "driver", "stages"}
    )
    spec = payload.get("spec")
    if isinstance(spec, dict):
        spec.pop("approved_at", None)
    for round_record in payload.get("verification_rounds") or []:
        if isinstance(round_record, dict):
            round_record.pop("verifier_context_id", None)
    return content_hash(payload)


def wall_seconds(result: StudyResult) -> float:
    """Return the wall-clock span across every recorded stage."""
    if not result.stages:
        return 0.0
    started = min(stage.started_at for stage in result.stages)
    finished = max(stage.finished_at for stage in result.stages)
    return max(0.0, (finished - started).total_seconds())


def stage_seconds(result: StudyResult) -> dict[str, float]:
    """Return the duration of each recorded stage in seconds."""
    return {
        stage.stage: max(
            0.0, (stage.finished_at - stage.started_at).total_seconds()
        )
        for stage in result.stages
    }


def load_record(run_path: Path) -> RunRecord:
    """Load one run directory containing ``run.json`` and ``result.json``.

    Args:
        run_path: Directory holding a completed run.

    Returns:
        The parsed run record.

    Raises:
        FileNotFoundError: Either manifest or result is missing.
    """
    manifest_path = run_path / "run.json"
    result_path = run_path / "result.json"
    if not manifest_path.exists() or not result_path.exists():
        raise FileNotFoundError(f"incomplete run directory: {run_path}")
    manifest = RunManifest.model_validate_json(
        manifest_path.read_text(encoding="utf-8")
    )
    result = load_result(result_path)
    return RunRecord(
        driver=result.driver,
        path=run_path,
        manifest=manifest,
        result=result,
        wall_seconds=wall_seconds(result),
        stage_seconds=stage_seconds(result),
        content_hash=research_content_hash(result),
    )


def discover_runs(root: Path) -> list[Path]:
    """Return every completed run directory below ``root``."""
    if not root.exists():
        return []
    return sorted(
        {
            path.parent
            for path in root.rglob("result.json")
            if (path.parent / "run.json").exists()
        }
    )


def _median(values: list[float]) -> float:
    """Return the median, or zero for an empty list."""
    return float(statistics.median(values)) if values else 0.0


def _summarise(driver: str, records: list[RunRecord]) -> DriverSummary:
    """Build one driver summary from its runs."""
    stages: dict[str, list[float]] = defaultdict(list)
    for record in records:
        for stage, seconds in record.stage_seconds.items():
            stages[stage].append(seconds)
    return DriverSummary(
        driver=driver,
        runs=len(records),
        content_hashes=tuple(sorted({record.content_hash for record in records})),
        median_wall_seconds=_median([record.wall_seconds for record in records]),
        min_wall_seconds=min(record.wall_seconds for record in records),
        max_wall_seconds=max(record.wall_seconds for record in records),
        median_calls=_median(
            [float(record.result.usage_total.calls) for record in records]
        ),
        median_input_tokens=_median(
            [
                float(record.result.usage_total.input_tokens)
                for record in records
            ]
        ),
        median_output_tokens=_median(
            [
                float(record.result.usage_total.output_tokens)
                for record in records
            ]
        ),
        median_cost_usd=_median(
            [
                record.result.usage_total.estimated_cost_usd
                for record in records
            ]
        ),
        median_verification_rounds=_median(
            [float(len(record.result.verification_rounds)) for record in records]
        ),
        median_stage_seconds={
            stage: _median(values) for stage, values in sorted(stages.items())
        },
    )


def build_report(root: Path) -> ComparisonReport:
    """Build a comparison report from every completed run below ``root``."""
    records = [load_record(path) for path in discover_runs(root)]
    grouped: dict[str, list[RunRecord]] = defaultdict(list)
    for record in records:
        grouped[record.driver].append(record)
    summaries = tuple(
        _summarise(driver, grouped[driver]) for driver in sorted(grouped)
    )
    spec_hashes = tuple(sorted({record.manifest.spec_hash for record in records}))
    packs_hashes = tuple(sorted({record.manifest.packs_hash for record in records}))
    content_hashes = {record.content_hash for record in records}
    notes: list[str] = []
    if len(spec_hashes) > 1:
        notes.append("spec hashes differ across runs; the inputs are not frozen")
    if len(packs_hashes) > 1:
        notes.append("pack hashes differ across runs; the inputs are not frozen")
    if not records:
        notes.append("no completed runs found")
    return ComparisonReport(
        generated_at=datetime.now(UTC).isoformat(),
        root=str(root),
        spec_hashes=spec_hashes,
        packs_hashes=packs_hashes,
        drivers=summaries,
        content_identical=len(content_hashes) == 1 and bool(records),
        notes=tuple(notes),
    )


def _table_header(columns: list[str]) -> list[str]:
    """Return a Markdown table header."""
    return [
        "| " + " | ".join(columns) + " |",
        "|" + "|".join(["---"] + ["---:"] * (len(columns) - 1)) + "|",
    ]


def render_markdown(report: ComparisonReport) -> str:
    """Render a comparison report as Markdown."""
    lines = [
        "# Driver comparison",
        "",
        f"Generated: `{report.generated_at}`",
        f"Root: `{report.root}`",
        f"Spec hashes: {', '.join(f'`{value[:12]}`' for value in report.spec_hashes) or '—'}",
        f"Pack hashes: {', '.join(f'`{value[:12]}`' for value in report.packs_hashes) or '—'}",
        "",
        "## Summary",
        "",
    ]
    lines.extend(
        _table_header(
            [
                "Driver",
                "Runs",
                "Median wall (s)",
                "Spread (s)",
                "Calls",
                "Input tokens",
                "Output tokens",
                "Cost (USD)",
                "Rounds",
            ]
        )
    )
    for summary in report.drivers:
        lines.append(
            "| "
            + " | ".join(
                [
                    summary.driver,
                    str(summary.runs),
                    f"{summary.median_wall_seconds:.3f}",
                    f"{summary.min_wall_seconds:.3f}–{summary.max_wall_seconds:.3f}",
                    f"{summary.median_calls:.1f}",
                    f"{summary.median_input_tokens:.0f}",
                    f"{summary.median_output_tokens:.0f}",
                    f"${summary.median_cost_usd:.4f}",
                    f"{summary.median_verification_rounds:.1f}",
                ]
            )
            + " |"
        )
    lines.extend(["", "## Stage medians (seconds)", ""])
    stages = sorted(
        {
            stage
            for summary in report.drivers
            for stage in summary.median_stage_seconds
        }
    )
    lines.extend(_table_header(["Driver", *stages]))
    for summary in report.drivers:
        values = [
            f"{summary.median_stage_seconds.get(stage, 0.0):.3f}"
            for stage in stages
        ]
        lines.append("| " + " | ".join([summary.driver, *values]) + " |")
    lines.extend(
        [
            "",
            "## Parity",
            "",
            "Content hashes identical across every run: "
            f"**{'yes' if report.content_identical else 'no'}**.",
        ]
    )
    for summary in report.drivers:
        hashes = ", ".join(value[:12] for value in summary.content_hashes)
        lines.append(f"- `{summary.driver}`: {hashes}")
    if report.notes:
        lines.extend(["", "## Notes", ""])
        lines.extend(f"- {note}" for note in report.notes)
    lines.append("")
    return "\n".join(lines)


def write_json_report(report: ComparisonReport, path: Path) -> None:
    """Write the comparison report as stable JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(report), indent=2, sort_keys=True),
        encoding="utf-8",
    )


def write_markdown_report(report: ComparisonReport, path: Path) -> None:
    """Write the comparison report as Markdown."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(report), encoding="utf-8")
