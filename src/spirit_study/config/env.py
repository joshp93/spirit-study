"""Environment and credential resolution."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from spirit_study.config.paths import project_root

DEFAULT_DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


@dataclass(frozen=True)
class Settings:
    """Resolved runtime configuration."""

    deepseek_api_key: str | None
    gemini_api_key: str | None
    openrouter_api_key: str | None
    deepseek_base_url: str
    gemini_base_url: str
    dashscope_api_key: str | None = None
    dashscope_base_url: str | None = None


def read_dotenv(path: Path) -> dict[str, str]:
    """Parse a simple ``KEY=VALUE`` dotenv file, ignoring comments and blanks."""
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_settings(root: Path | None = None) -> Settings:
    """Load settings from the environment, with ``.env`` as a fallback."""
    dotenv = read_dotenv((root or project_root()) / ".env")

    def get(name: str) -> str | None:
        return os.environ.get(name) or dotenv.get(name) or None

    return Settings(
        deepseek_api_key=get("DEEPSEEK_API_KEY") or get("ANTHROPIC_AUTH_TOKEN"),
        gemini_api_key=get("GEMINI_API_KEY") or get("GOOGLE_API_KEY"),
        openrouter_api_key=get("OPENROUTER_API_KEY"),
        deepseek_base_url=get("DEEPSEEK_BASE_URL") or DEFAULT_DEEPSEEK_BASE_URL,
        gemini_base_url=get("GEMINI_BASE_URL") or DEFAULT_GEMINI_BASE_URL,
        dashscope_api_key=get("DASHSCOPE_API_KEY") or get("QWEN_API_KEY"),
        dashscope_base_url=get("DASHSCOPE_BASE_URL") or get("QWEN_BASE_URL"),
    )
