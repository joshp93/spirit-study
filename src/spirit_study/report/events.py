"""Append-only JSONL progress logs and a live event viewer."""

from __future__ import annotations

import json
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

from spirit_study.contracts.events import EventSink


def _clip(value: object, limit: int = 160) -> str:
    """Flatten and truncate a value for one console line."""
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def format_event(event: dict[str, Any]) -> str:
    """Format one event for a terminal."""
    kind = event.get("kind")
    if kind == "run_start":
        return f"\n=== run {event.get('run_id')} · driver {event.get('driver')} ===\n"
    if kind == "run_end":
        return (
            f"\n=== run complete · {event.get('calls')} calls · ${event.get('cost', 0):.4f} ===\n"
        )
    if kind == "run_error":
        return f"\n=== run failed: {_clip(event.get('error'))} ===\n"
    if kind == "pack_start":
        return f"\n▶ pack {event.get('pack_id')}\n"
    if kind == "call_start":
        return f"\n→ {event.get('task')} {event.get('label', '')}\n"
    if kind == "delta":
        label = event.get("label")
        prefix = f"[{label}] " if label and event.get("task") == "analyst" else ""
        return prefix + str(event.get("text", ""))
    if kind == "call_end":
        usage = event.get("usage") or {}
        return (
            f"\n✓ {event.get('task')} · {event.get('model_profile') or '?'} · "
            f"{usage.get('input_tokens', 0):,} in / "
            f"{usage.get('output_tokens', 0):,} out · "
            f"{event.get('seconds', 0):.1f}s\n"
        )
    if kind == "finding":
        return (
            f"  • finding {event.get('finding_id')} "
            f"[{event.get('confidence')}] {_clip(event.get('claim'))}\n"
        )
    if kind == "question":
        return (
            f"  ? question {event.get('question_id')} "
            f"[{event.get('complexity')}] {_clip(event.get('why'))}\n"
        )
    if kind == "definition":
        return (
            f"\n= definition {event.get('definition_id')} "
            f"({event.get('confidence')}) · {event.get('findings')} findings\n"
        )
    if kind == "verification":
        return (
            f"\n! verification round {event.get('round')} · "
            f"{event.get('blocking')} blocking · {event.get('checks')} checks\n"
        )
    if kind == "consultation_wait":
        return (
            f"\n… consultation wait: {event.get('pending')} pending, "
            f"{event.get('deadline')}s deadline\n"
        )
    if kind == "consultation_result":
        return f"\n… consultation wait finished: {event.get('unresolved')} unresolved\n"
    if kind == "consultation_start":
        return f"\n… consulting {event.get('question_id')} [{event.get('complexity')}]\n"
    if kind == "consultation_end":
        return (
            f"\n… consultation {event.get('question_id')} "
            f"({event.get('confidence')}): {_clip(event.get('conclusion'))}\n"
        )
    if kind == "consultation_error":
        return f"\n… consultation {event.get('question_id')} failed: {_clip(event.get('error'))}\n"
    if kind == "panel_message":
        panel = event.get("panel", "panel")
        speaker = event.get("speaker") or "speaker"
        return f"\n[{panel}] {speaker}: {event.get('text', '')}\n"
    if kind == "panel_start":
        return f"\n▶ {event.get('panel', 'panel')} · {event.get('definition_id', '')}\n"
    if kind == "panel_end":
        return (
            f"\n✓ {event.get('panel', 'panel')} · {event.get('verdict')} · "
            f"{event.get('confidence')}\n"
        )
    if kind == "thesis_start":
        return "\n▶ thesis writer\n"
    if kind == "thesis_end":
        return f"\n✓ thesis · {event.get('claims')} claims · {event.get('path')}\n"
    if kind == "thesis_error":
        return f"\n✗ thesis failed: {_clip(event.get('error'))}\n"
    return ""


class EventLog(EventSink):
    """Append events to a JSONL file and optionally echo them live."""

    def __init__(self, path: Path, echo: bool = True):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.echo = echo
        self._lock = threading.Lock()
        self._handle = self.path.open("a", encoding="utf-8")

    def emit(self, kind: str, **data: Any) -> None:
        """Write one event and echo it when enabled."""
        record = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "kind": kind,
            **data,
        }
        line = json.dumps(record, ensure_ascii=False)
        with self._lock:
            self._handle.write(line + "\n")
            self._handle.flush()
            if self.echo:
                print(format_event(record), end="", flush=True)

    def close(self) -> None:
        """Close the event file."""
        with self._lock:
            self._handle.close()

    def __enter__(self) -> EventLog:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def tail_events(
    path: Path,
    *,
    follow: bool = True,
    from_start: bool = True,
    tail: int = 0,
    stream: TextIO | None = None,
) -> None:
    """Print events from a JSONL file, optionally waiting for new lines.

    Args:
        path: Event log to read.
        follow: Keep polling after reaching the current end of file.
        from_start: Read existing lines before following new ones.
        tail: Print only the last ``tail`` existing lines before following.
        stream: Output stream; defaults to stdout.
    """
    import sys

    out = stream or sys.stdout
    path = Path(path)
    offset = 0 if from_start or not path.exists() else path.stat().st_size
    if tail > 0 and path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()[-tail:]
        for line in lines:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            out.write(format_event(event))
            out.flush()
        offset = path.stat().st_size
    while True:
        if path.exists():
            with path.open("r", encoding="utf-8") as handle:
                handle.seek(offset)
                for line in handle:
                    if not line.strip():
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    out.write(format_event(event))
                    out.flush()
                offset = handle.tell()
        if not follow:
            return
        time.sleep(0.2)
