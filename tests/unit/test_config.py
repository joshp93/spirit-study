from __future__ import annotations

import pytest

from spirit_study.config.env import Settings
from spirit_study.config.registry import load_profiles, load_roles, resolve


def make_settings(**overrides: str | None) -> Settings:
    """Build settings with empty credentials unless overridden."""
    values: dict[str, str | None] = {
        "deepseek_api_key": None,
        "gemini_api_key": None,
        "openrouter_api_key": None,
        "deepseek_base_url": "https://example.invalid/v1",
        "gemini_base_url": "https://example.invalid/v1",
        "dashscope_api_key": None,
        "dashscope_base_url": None,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_profiles_include_expected_models() -> None:
    profiles = load_profiles()
    assert profiles["gemini-flash"].model == "gemini-3.8-flash"
    assert profiles["deepseek-flash"].provider == "openai_compat"


def test_deepseek_profiles_have_prices_and_full_context() -> None:
    profiles = load_profiles()
    assert profiles["deepseek-flash"].input_price_per_mtok == 0.30
    assert profiles["deepseek-flash"].output_price_per_mtok == 1.20
    assert profiles["deepseek-flash"].context_window == 1_000_000
    assert profiles["deepseek-pro"].input_price_per_mtok == 1.32
    assert profiles["deepseek-pro"].output_price_per_mtok == 3.96
    assert profiles["deepseek-pro"].context_window == 1_000_000


def test_qwen_profile_disables_thinking() -> None:
    profiles = load_profiles()
    assert profiles["qwen-max"].extra_body == {"enable_thinking": False}
    assert profiles["qwen-max"].base_url.startswith(
        "https://dashscope-intl.aliyuncs.com"
    )


def test_roles_reference_known_profiles() -> None:
    profiles = load_profiles()
    roles = load_roles()
    assert roles["analyst"] == "deepseek-flash"
    for value in roles.values():
        names = value if isinstance(value, list) else [value]
        for name in names:
            assert name in profiles


def test_resolve_requires_credential() -> None:
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        resolve("deepseek-flash", make_settings())


def test_resolve_returns_credential() -> None:
    resolved = resolve("deepseek-flash", make_settings(deepseek_api_key="secret"))
    assert resolved.api_key == "secret"
    assert resolved.profile.name == "deepseek-flash"


def test_resolve_qwen_uses_dashscope_key() -> None:
    resolved = resolve("qwen-max", make_settings(dashscope_api_key="qwen-secret"))
    assert resolved.api_key == "qwen-secret"
    assert resolved.profile.name == "qwen-max"


def test_resolve_qwen_allows_base_url_override() -> None:
    override = "https://workspace.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1"
    resolved = resolve(
        "qwen-max",
        make_settings(dashscope_api_key="qwen-secret", dashscope_base_url=override),
    )
    assert resolved.profile.base_url == override
