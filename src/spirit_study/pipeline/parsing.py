"""Strict parsing of model JSON into contracts."""

from __future__ import annotations

import json

from pydantic import BaseModel, ValidationError

from spirit_study.contracts.analyst import AnalystOutput
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.verification import Verification


def extract_json_object(text: str) -> str:
    """Return the first balanced JSON object embedded in a reply.

    Args:
        text: Model output that may contain prose or Markdown fences.

    Returns:
        The substring from the first ``{`` to its matching ``}``.

    Raises:
        ValueError: No balanced object is present.
    """
    start = text.find("{")
    if start == -1:
        raise ValueError("no JSON object found")
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    raise ValueError("unterminated JSON object")


def parse_json_object(text: str) -> dict[str, object]:
    """Parse a JSON object, tolerating Markdown fences and surrounding prose."""
    cleaned = text.strip()
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        try:
            value = json.loads(extract_json_object(cleaned))
        except (ValueError, json.JSONDecodeError) as exc:
            raise ValueError(f"model did not return JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("model JSON must be an object")
    return value


def parse_model[ModelT: BaseModel](text: str, model: type[ModelT]) -> ModelT:
    """Parse JSON and validate it against a contract."""
    data = parse_json_object(text)
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"model output failed {model.__name__}: {exc}") from exc


def parse_analyst_output(text: str) -> AnalystOutput:
    """Parse one analyst reply."""
    return parse_model(text, AnalystOutput)


def parse_definition(text: str) -> Definition:
    """Parse one synthesis reply."""
    return parse_model(text, Definition)


def parse_verification(text: str) -> Verification:
    """Parse one verification reply."""
    return parse_model(text, Verification)
