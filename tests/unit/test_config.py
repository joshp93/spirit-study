from __future__ import annotations

import pytest

from spirit_study.config.env import Settings
from spirit_study.config.registry import load_profiles, resolve


def make_settings(**overrides: str | None) -> Settings:
    """Build settings with empty credentials unless overridden."""
    values: dict[str, str | None] = {
        "deepseek_api_key": None,
        "gemini_api_key": None,
        "openrouter_api_key": None,
        "deepseek_base_url": "https://example.invalid/v1",
        "gemini_base_url": "https://example.invalid/v1",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_profiles_include_expected_models() -> None:
    profiles = load_profiles()
    assert profiles["gemini-flash"].model == "gemini-3.8-flash"
    assert profiles["deepseek-flash"].provider == "openai_compat"


def test_resolve_requires_credential() -> None:
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        resolve("deepseek-flash", make_settings())


def test_resolve_returns_credential() -> None:
    resolved = resolve("deepseek-flash", make_settings(deepseek_api_key="secret"))
    assert resolved.api_key == "secret"
    assert resolved.profile.name == "deepseek-flash"
