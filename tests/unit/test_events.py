from __future__ import annotations

from io import StringIO
from pathlib import Path

from spirit_study.report.events import EventLog, format_event, tail_events


def test_event_log_and_tail(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    log = EventLog(path, echo=False)
    log.emit("run_start", run_id="run-1", driver="scripted", llm="live")
    log.emit("finding", finding_id="f1", confidence="high", claim="A claim")
    log.close()

    stream = StringIO()
    tail_events(path, follow=False, stream=stream)

    text = stream.getvalue()
    assert "run run-1" in text
    assert "finding f1" in text


def test_delta_is_printed_verbatim() -> None:
    assert format_event({"kind": "delta", "text": "partial output"}) == (
        "partial output"
    )
