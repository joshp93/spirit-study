"""Model identifier normalisation."""

from __future__ import annotations

import re

CONTEXT_MARKERS = re.compile(r"(?:\s*\[[^\]]*\])+\s*$")


def strip_model_markers(model_id: str) -> str:
    """Remove trailing context markers such as ``[1m]`` from a model id.

    Args:
        model_id: A model identifier that may carry a harness marker.

    Returns:
        The identifier with trailing bracketed markers removed.
    """
    return CONTEXT_MARKERS.sub("", model_id.strip())
