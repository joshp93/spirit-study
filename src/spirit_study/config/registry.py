"""Model profile loading and credential resolution."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from spirit_study.config.env import Settings

DEFAULT_PROFILES_PATH = Path(__file__).with_name("models.yaml")


@dataclass(frozen=True)
class ModelProfile:
    """A named model endpoint and its cost metadata."""

    name: str
    provider: str
    base_url: str
    model: str
    api_key_env: str
    context_window: int
    input_price_per_mtok: float
    output_price_per_mtok: float


@dataclass(frozen=True)
class ResolvedModel:
    """A model profile paired with its credential."""

    profile: ModelProfile
    api_key: str


def load_profiles(path: Path | None = None) -> dict[str, ModelProfile]:
    """Load model profiles from ``models.yaml``."""
    data = yaml.safe_load((path or DEFAULT_PROFILES_PATH).read_text(encoding="utf-8")) or {}
    return {
        name: ModelProfile(name=name, **raw)
        for name, raw in (data.get("profiles") or {}).items()
    }


def resolve(
    name: str,
    settings: Settings,
    profiles: dict[str, ModelProfile] | None = None,
) -> ResolvedModel:
    """Resolve a profile name to a model plus credential."""
    profiles = profiles or load_profiles()
    if name not in profiles:
        raise KeyError(f"Unknown model profile: {name}")
    profile = profiles[name]
    api_key = getattr(settings, profile.api_key_env.lower(), None)
    if not api_key:
        raise RuntimeError(f"Missing credential for {name}: set {profile.api_key_env}")
    return ResolvedModel(profile=profile, api_key=api_key)
