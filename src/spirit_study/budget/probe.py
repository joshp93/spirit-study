"""Capability probes for OpenAI-compatible model profiles."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

import httpx

from spirit_study.config.env import Settings, load_settings
from spirit_study.config.registry import ModelProfile, load_profiles, resolve
from spirit_study.llm.model_id import strip_model_markers
from spirit_study.llm.openai_compat import auth_headers, chat_completions_url

PROBE_MAX_TOKENS = 16
PROBE_TIMEOUT_SECONDS = 60.0
TOOL_PROBE_MAX_TOKENS = 32

CHAT_PROMPT = "Reply with a JSON object: {}"
TOOL_PROMPT = "Call the ping tool with no arguments."
PROBE_TOOL = {
    "type": "function",
    "function": {
        "name": "ping",
        "description": "Return pong.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}
SEED_MARKER = re.compile(r"\bseed\b", re.IGNORECASE)


@dataclass(frozen=True)
class ProfileCapabilities:
    """What one model profile supports, as observed by a live probe."""

    profile: str
    model: str
    base_url: str
    ready: bool
    chat_completions: bool = False
    json_mode: bool | None = None
    seed: bool | None = None
    tool_calling: bool | None = None
    streaming: bool | None = None
    latency_ms: int | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None
    notes: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class CapabilityMatrix:
    """Capability results for one or more profiles."""

    generated_at: str
    profiles: tuple[ProfileCapabilities, ...]


def _failure(
    name: str,
    model: str,
    base_url: str,
    error: str,
    notes: tuple[str, ...] = (),
) -> ProfileCapabilities:
    """Build a probe result for a profile that could not be used."""
    return ProfileCapabilities(
        profile=name,
        model=model,
        base_url=base_url,
        ready=False,
        error=error,
        notes=notes,
    )


def _usage_counts(payload: dict[str, Any]) -> tuple[int, int]:
    """Return input and output token counts from a usage block."""
    raw = payload.get("usage") or {}
    input_tokens = int(raw.get("prompt_tokens") or raw.get("input_tokens") or 0)
    output_tokens = int(raw.get("completion_tokens") or raw.get("output_tokens") or 0)
    return input_tokens, output_tokens


def _post_chat(
    client: httpx.Client,
    url: str,
    api_key: str,
    body: dict[str, Any],
) -> httpx.Response:
    """Post a chat-completions body and return the raw response."""
    return client.post(url, headers=auth_headers(api_key), json=body)


def _probe_tool_calling(
    client: httpx.Client,
    url: str,
    api_key: str,
    model: str,
) -> bool:
    """Return whether the endpoint accepts a tool-calling request."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": TOOL_PROMPT}],
        "tools": [PROBE_TOOL],
        "tool_choice": "auto",
        "temperature": 0,
        "max_tokens": TOOL_PROBE_MAX_TOKENS,
    }
    try:
        response = _post_chat(client, url, api_key, body)
    except httpx.HTTPError:
        return False
    return response.status_code < 400


def _probe_streaming(
    client: httpx.Client,
    url: str,
    api_key: str,
    model: str,
) -> bool:
    """Return whether the endpoint streams server-sent events."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": CHAT_PROMPT}],
        "temperature": 0,
        "max_tokens": PROBE_MAX_TOKENS,
        "stream": True,
    }
    try:
        with client.stream(
            "POST", url, headers=auth_headers(api_key), json=body
        ) as response:
            if response.status_code >= 400:
                return False
            for line in response.iter_lines():
                text_line = line.decode() if isinstance(line, bytes) else line
                if text_line.startswith("data:"):
                    return True
    except httpx.HTTPError:
        return False
    return False


def probe_profile(
    name: str,
    settings: Settings | None = None,
    profiles: dict[str, ModelProfile] | None = None,
    *,
    http_client: httpx.Client | None = None,
    full: bool = False,
) -> ProfileCapabilities:
    """Probe one profile with a minimal live request.

    Args:
        name: Profile name from ``models.yaml``.
        settings: Settings override; loaded from the environment by default.
        profiles: Profile map override; loaded from ``models.yaml`` by default.
        http_client: Injected client, mainly for tests.
        full: Also probe tool calling and streaming.

    Returns:
        Observed capabilities. Missing credentials produce ``ready=False`` rather
        than an exception.
    """
    settings = settings or load_settings()
    profiles = profiles or load_profiles()
    profile = profiles[name]
    model = strip_model_markers(profile.model)
    try:
        resolved = resolve(name, settings, profiles)
    except (KeyError, RuntimeError) as exc:
        return _failure(name, model, profile.base_url, str(exc))

    client = http_client or httpx.Client(timeout=PROBE_TIMEOUT_SECONDS)
    try:
        return _probe_resolved(
            name, resolved.profile, resolved.api_key, client, full=full
        )
    finally:
        if http_client is None:
            client.close()


def _probe_resolved(
    name: str,
    profile: ModelProfile,
    api_key: str,
    client: httpx.Client,
    *,
    full: bool,
) -> ProfileCapabilities:
    """Probe one resolved profile with an already-open client."""
    model = strip_model_markers(profile.model)
    url = chat_completions_url(profile.base_url)
    notes: list[str] = []
    body: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": CHAT_PROMPT}],
        "temperature": 0,
        "max_tokens": PROBE_MAX_TOKENS,
        "response_format": {"type": "json_object"},
        "seed": 42,
    }
    started = perf_counter()
    try:
        response = _post_chat(client, url, api_key, body)
    except httpx.HTTPError as exc:
        return _failure(name, model, profile.base_url, f"request failed: {exc}")
    latency_ms = int((perf_counter() - started) * 1000)

    json_mode = response.status_code < 400
    seed = response.status_code < 400
    if response.status_code >= 400 and "response_format" in response.text:
        body.pop("response_format", None)
        json_mode = False
        notes.append("response_format rejected; JSON mode unavailable")
        try:
            response = _post_chat(client, url, api_key, body)
        except httpx.HTTPError as exc:
            return _failure(name, model, profile.base_url, f"request failed: {exc}")
    if response.status_code >= 400 and SEED_MARKER.search(response.text):
        body.pop("seed", None)
        seed = False
        notes.append("seed rejected; determinism relies on temperature 0")
        try:
            response = _post_chat(client, url, api_key, body)
        except httpx.HTTPError as exc:
            return _failure(name, model, profile.base_url, f"request failed: {exc}")

    if response.status_code >= 400:
        return _failure(
            name,
            model,
            profile.base_url,
            f"HTTP {response.status_code}: {response.text[:300]}",
            tuple(notes),
        )
    try:
        payload = response.json()
    except ValueError:
        return _failure(
            name, model, profile.base_url, "response was not JSON", tuple(notes)
        )
    input_tokens, output_tokens = _usage_counts(payload)
    tool_calling = (
        _probe_tool_calling(client, url, api_key, model) if full else None
    )
    streaming = (
        _probe_streaming(client, url, api_key, model) if full else None
    )
    return ProfileCapabilities(
        profile=name,
        model=model,
        base_url=profile.base_url,
        ready=True,
        chat_completions=True,
        json_mode=json_mode,
        seed=seed,
        tool_calling=tool_calling,
        streaming=streaming,
        latency_ms=latency_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        notes=tuple(notes),
    )


def probe_all(
    names: list[str] | None = None,
    settings: Settings | None = None,
    profiles: dict[str, ModelProfile] | None = None,
    *,
    http_client: httpx.Client | None = None,
    full: bool = False,
) -> CapabilityMatrix:
    """Probe every selected profile and return one matrix."""
    settings = settings or load_settings()
    profiles = profiles or load_profiles()
    selected = names or sorted(profiles)
    client = http_client or httpx.Client(timeout=PROBE_TIMEOUT_SECONDS)
    try:
        results = tuple(
            probe_profile(
                name,
                settings,
                profiles,
                http_client=client,
                full=full,
            )
            for name in selected
        )
    finally:
        if http_client is None:
            client.close()
    return CapabilityMatrix(
        generated_at=datetime.now(UTC).isoformat(),
        profiles=results,
    )


def write_matrix(matrix: CapabilityMatrix, path: Path) -> None:
    """Write a capability matrix as stable JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(matrix), indent=2, sort_keys=True),
        encoding="utf-8",
    )
