"""Compact pack serialisation for analyst prompts."""

from __future__ import annotations

import json
from typing import Any

from spirit_study.contracts.occurrence import Occurrence, Passage
from spirit_study.contracts.run import Pack


def passage_for_prompt(passage: Passage) -> dict[str, Any]:
    """Return the passage fields an analyst needs.

    Args:
        passage: A stored context passage.

    Returns:
        A compact payload with the passage text and its occurrence IDs.
    """
    return {
        "passage_id": passage.passage_id,
        "corpus": passage.corpus,
        "ref": f"{passage.start_ref} -> {passage.end_ref}",
        "text": passage.text,
        "occurrence_ids": passage.occurrence_ids,
    }


def occurrence_for_prompt(occurrence: Occurrence) -> dict[str, Any]:
    """Return the occurrence fields an analyst needs.

    Args:
        occurrence: A focus occurrence in a pack.

    Returns:
        A compact payload that keeps the citation ID and the lexeme evidence.
    """
    return {
        "occ_id": occurrence.occ_id,
        "ref": occurrence.ref_eng,
        "surface": occurrence.surface,
        "transliteration": occurrence.transliteration,
        "gloss": occurrence.gloss,
        "morphology": occurrence.morphology,
        "strong_base": occurrence.strong_base,
        "editor_sense_hint": occurrence.editor_sense_hint,
        "corpus_section": occurrence.corpus_section,
    }


def pack_for_prompt(pack: Pack) -> dict[str, Any]:
    """Return a compact, stable prompt payload for one pack.

    Args:
        pack: The frozen pack assigned to one analyst.

    Returns:
        The prompt payload with passage text and the required occurrence fields.
    """
    return {
        "pack_id": pack.pack_id,
        "passages": [
            passage_for_prompt(passage) for passage in pack.passages
        ],
        "occurrences": [
            occurrence_for_prompt(occurrence)
            for occurrence in pack.occurrences
        ],
    }


def pack_json(pack: Pack) -> str:
    """Return the compact pack payload as stable, whitespace-free JSON.

    Args:
        pack: The frozen pack assigned to one analyst.

    Returns:
        A deterministic JSON string used in renderings and hashes.
    """
    return json.dumps(
        pack_for_prompt(pack),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
