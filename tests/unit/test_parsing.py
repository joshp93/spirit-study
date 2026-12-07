from __future__ import annotations

import pytest

from spirit_study.pipeline.parsing import extract_json_object, parse_json_object


def test_plain_json_object_is_parsed() -> None:
    assert parse_json_object('{"a": 1}') == {"a": 1}


def test_markdown_fenced_json_is_parsed() -> None:
    text = '```json\n{"a": 1, "b": [2]}\n```'
    assert parse_json_object(text) == {"a": 1, "b": [2]}


def test_prose_wrapped_json_is_parsed() -> None:
    text = 'Here is the result:\n{"a": 1}\nEnd of reply.'
    assert parse_json_object(text) == {"a": 1}


def test_braces_inside_strings_do_not_close_the_object() -> None:
    text = 'prefix {"a": "}", "b": {"c": "{"}} suffix'
    assert parse_json_object(text) == {"a": "}", "b": {"c": "{"}}
    assert extract_json_object(text) == '{"a": "}", "b": {"c": "{"}}'


def test_missing_object_raises() -> None:
    with pytest.raises(ValueError, match="did not return JSON"):
        parse_json_object("no json here")


def test_unterminated_object_raises() -> None:
    with pytest.raises(ValueError, match="did not return JSON"):
        parse_json_object('{"a": 1')


def test_non_object_json_is_rejected() -> None:
    with pytest.raises(ValueError, match="must be an object"):
        parse_json_object("[1, 2, 3]")
