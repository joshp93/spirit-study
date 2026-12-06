"""Strict parsing of model JSON into contracts."""

from __future__ import annotations

import json

from pydantic import BaseModel, ValidationError

from spirit_study.contracts.analyst import AnalystOutput
from spirit_study.contracts.definition import Definition
from spirit_study.contracts.verification import Verification


def parse_json_object(text: str) -> dict[str, object]:
    """Parse a JSON object, raising ``ValueError`` for anything else."""
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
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
