"""The event sink used for live progress reporting."""

from __future__ import annotations

from typing import Any, Protocol


class EventSink(Protocol):
    """A destination for structured progress events."""

    def emit(self, kind: str, **data: Any) -> None:
        """Record one event."""
        ...
