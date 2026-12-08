from __future__ import annotations

from pathlib import Path

import pytest

from spirit_study.pipeline.prompts import PromptRegistry, prompt_hash

VARIABLES = {
    "question": "What is spirit?",
    "spec_json": "{}",
    "pack_id": "pack-001",
    "pack_json": "[]",
    "instructions": "Be careful.",
}


def test_registry_lists_expected_templates() -> None:
    registry = PromptRegistry()
    assert registry.names() == ["analyst", "synthesis", "thesis", "verification"]


def test_render_is_deterministic_and_hashes_content() -> None:
    registry = PromptRegistry()
    first = registry.render("analyst", VARIABLES)
    second = registry.render("analyst", VARIABLES)
    assert first.text == second.text
    assert first.content_hash == second.content_hash
    assert first.content_hash == prompt_hash(first.text)
    assert "pack-001" in first.text
    assert len(first.content_hash) == 64


def test_render_changes_hash_when_variables_change() -> None:
    registry = PromptRegistry()
    first = registry.render("analyst", VARIABLES)
    changed = dict(VARIABLES, pack_id="pack-002")
    second = registry.render("analyst", changed)
    assert first.content_hash != second.content_hash


def test_missing_variable_raises() -> None:
    registry = PromptRegistry()
    with pytest.raises(KeyError):
        registry.render("analyst", {"question": "only one"})


def test_copy_to_run_directory(tmp_path: Path) -> None:
    registry = PromptRegistry()
    records = registry.copy_to(tmp_path)
    assert len(records) == 4
    assert (tmp_path / "analyst.md").exists()
    reloaded = PromptRegistry(tmp_path)
    assert reloaded.names() == registry.names()
    assert reloaded.template_hash("analyst") == registry.template_hash("analyst")
