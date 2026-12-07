from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from spirit_study.contracts.result import StageRecord, StudyResult, Usage
from spirit_study.contracts.run import RunManifest
from spirit_study.contracts.verification import Verification
from spirit_study.pipeline.assemble import write_result
from spirit_study.pipeline.prepare import default_spec
from spirit_study.report.compare import (
    build_report,
    render_markdown,
    research_content_hash,
    wall_seconds,
)

START = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)


def make_result(
    driver: str,
    *,
    analyst_seconds: float = 8,
    occurrence_count: int = 1,
) -> StudyResult:
    """Build a result with three sequential stages."""
    analyst_done = START + timedelta(seconds=analyst_seconds)
    synthesis_done = analyst_done + timedelta(seconds=1)
    verification_done = synthesis_done + timedelta(seconds=1)
    return StudyResult(
        run_id="run-1",
        driver=driver,
        spec=default_spec(approved=True),
        occurrence_count=occurrence_count,
        stages=[
            StageRecord(
                stage="analyst",
                started_at=START,
                finished_at=analyst_done,
                usage=Usage(calls=2, input_tokens=200, output_tokens=40),
            ),
            StageRecord(
                stage="synthesis",
                started_at=analyst_done,
                finished_at=synthesis_done,
                usage=Usage(calls=1, input_tokens=50, output_tokens=10),
            ),
            StageRecord(
                stage="verification",
                started_at=synthesis_done,
                finished_at=verification_done,
                usage=Usage(calls=1, input_tokens=50, output_tokens=10),
            ),
        ],
        usage_total=Usage(
            calls=4,
            input_tokens=300,
            output_tokens=60,
            estimated_cost_usd=0.03,
        ),
    )


def write_run(
    root: Path,
    driver: str,
    index: int,
    *,
    analyst_seconds: float = 8,
    occurrence_count: int = 1,
) -> Path:
    """Write one complete run directory."""
    path = root / driver / f"run-{index:02d}"
    path.mkdir(parents=True)
    result = make_result(
        driver,
        analyst_seconds=analyst_seconds,
        occurrence_count=occurrence_count,
    )
    write_result(result, path / "result.json")
    manifest = RunManifest(
        run_id="run-1",
        created_at=START,
        spec=result.spec,
        spec_hash="spec-hash",
        packs_hash="packs-hash",
        occurrence_count=occurrence_count,
    )
    (path / "run.json").write_text(
        manifest.model_dump_json(indent=2), encoding="utf-8"
    )
    return path


def test_report_groups_drivers_and_reports_medians(tmp_path: Path) -> None:
    write_run(tmp_path, "scripted", 1, analyst_seconds=8)
    write_run(tmp_path, "scripted", 2, analyst_seconds=18)
    write_run(tmp_path, "langgraph", 1, analyst_seconds=28)
    write_run(tmp_path, "langgraph", 2, analyst_seconds=38)

    report = build_report(tmp_path)

    assert [summary.driver for summary in report.drivers] == [
        "langgraph",
        "scripted",
    ]
    scripted = report.drivers[1]
    assert scripted.runs == 2
    assert scripted.median_wall_seconds == 15.0
    assert scripted.min_wall_seconds == 10.0
    assert scripted.max_wall_seconds == 20.0
    assert scripted.median_calls == 4.0
    assert scripted.median_stage_seconds == {
        "analyst": 13.0,
        "synthesis": 1.0,
        "verification": 1.0,
    }
    assert report.spec_hashes == ("spec-hash",)
    assert report.packs_hashes == ("packs-hash",)
    assert report.content_identical is True


def test_report_detects_different_research_content(tmp_path: Path) -> None:
    write_run(tmp_path, "scripted", 1, occurrence_count=1)
    write_run(tmp_path, "langgraph", 1, occurrence_count=2)

    report = build_report(tmp_path)

    assert report.content_identical is False


def test_research_content_hash_ignores_run_identity_driver_and_timings() -> None:
    first = make_result("scripted", analyst_seconds=8)
    second = make_result("langgraph", analyst_seconds=30).model_copy(
        update={"run_id": "run-2"}
    )
    changed = make_result("scripted", analyst_seconds=8, occurrence_count=2)

    assert research_content_hash(first) == research_content_hash(second)
    assert research_content_hash(first) != research_content_hash(changed)


def test_research_content_hash_ignores_verifier_context_id() -> None:
    first = make_result("scripted").model_copy(
        update={
            "verification_rounds": [
                Verification(
                    round=1,
                    verifier_context_id="fake-fresh-run-01",
                    summary="ok",
                )
            ]
        }
    )
    second = first.model_copy(
        update={
            "verification_rounds": [
                Verification(
                    round=1,
                    verifier_context_id="fake-fresh-run-02",
                    summary="ok",
                )
            ]
        }
    )

    assert research_content_hash(first) == research_content_hash(second)


def test_wall_seconds_spans_overlapping_stages() -> None:
    result = make_result("scripted", analyst_seconds=10)
    stages = [
        StageRecord(
            stage="analyst",
            started_at=START,
            finished_at=START + timedelta(seconds=10),
        ),
        StageRecord(
            stage="synthesis",
            started_at=START + timedelta(seconds=5),
            finished_at=START + timedelta(seconds=15),
        ),
    ]
    result = result.model_copy(update={"stages": stages})

    assert wall_seconds(result) == 15.0


def test_render_markdown_contains_the_summary_and_parity(tmp_path: Path) -> None:
    write_run(tmp_path, "scripted", 1, analyst_seconds=8)
    write_run(tmp_path, "langgraph", 1, analyst_seconds=8)

    markdown = render_markdown(build_report(tmp_path))

    assert "# Driver comparison" in markdown
    assert "| Driver | Runs | Median wall (s)" in markdown
    assert "`scripted`" in markdown
    assert "`langgraph`" in markdown
    assert "Content hashes identical across every run: **yes**" in markdown


def test_incomplete_directories_are_ignored(tmp_path: Path) -> None:
    incomplete = tmp_path / "scripted" / "run-01"
    incomplete.mkdir(parents=True)
    write_result(make_result("scripted"), incomplete / "result.json")

    report = build_report(tmp_path)

    assert report.drivers == ()
    assert "no completed runs found" in report.notes
