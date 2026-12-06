from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

from spirit_study.budget.probe import (
    probe_all,
    probe_profile,
    write_matrix,
)
from spirit_study.config.env import Settings
from spirit_study.config.registry import ModelProfile


def make_settings(deepseek_api_key: str | None = "secret") -> Settings:
    """Build settings with one resolvable credential."""
    return Settings(
        deepseek_api_key=deepseek_api_key,
        gemini_api_key=None,
        openrouter_api_key=None,
        deepseek_base_url="https://example.test/v1",
        gemini_base_url="https://example.test/v1",
    )


def make_profiles(model: str = "deepseek-flash[1m]") -> dict[str, ModelProfile]:
    """Build one profile with a marker in its model id."""
    return {
        "deepseek-flash": ModelProfile(
            name="deepseek-flash",
            provider="openai_compat",
            base_url="https://example.test/v1",
            model=model,
            api_key_env="DEEPSEEK_API_KEY",
            context_window=1000,
            input_price_per_mtok=1.0,
            output_price_per_mtok=2.0,
        )
    }


def chat_response() -> httpx.Response:
    """Build a successful probe response."""
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": "{}"}}],
            "usage": {"prompt_tokens": 4, "completion_tokens": 2},
        },
    )


def make_handler(
    bodies: list[dict[str, Any]], *, reject_json: bool = False
) -> Any:
    """Build a mock handler for chat, tool and streaming probes."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if body.get("stream"):
            return httpx.Response(
                200,
                content=b'data: {"choices": []}\n\n',
                headers={"content-type": "text/event-stream"},
            )
        if "tools" in body:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": None, "tool_calls": []}}
                    ]
                },
            )
        if reject_json and "response_format" in body:
            return httpx.Response(
                400, text="response_format is not supported"
            )
        return chat_response()

    return handler


def test_probe_reports_the_capability_matrix() -> None:
    bodies: list[dict[str, Any]] = []
    client = httpx.Client(
        transport=httpx.MockTransport(make_handler(bodies))
    )
    matrix = probe_all(
        ["deepseek-flash"],
        settings=make_settings(),
        profiles=make_profiles(),
        http_client=client,
        full=True,
    )

    item = matrix.profiles[0]
    assert item.ready is True
    assert item.chat_completions is True
    assert item.json_mode is True
    assert item.seed is True
    assert item.tool_calling is True
    assert item.streaming is True
    assert item.model == "deepseek-flash"
    assert item.input_tokens == 4
    assert item.output_tokens == 2
    assert item.latency_ms is not None
    assert all(body["model"] == "deepseek-flash" for body in bodies)


def test_probe_records_a_rejected_json_mode() -> None:
    bodies: list[dict[str, Any]] = []
    client = httpx.Client(
        transport=httpx.MockTransport(
            make_handler(bodies, reject_json=True)
        )
    )

    item = probe_profile(
        "deepseek-flash",
        make_settings(),
        make_profiles(),
        http_client=client,
    )

    assert item.ready is True
    assert item.json_mode is False
    assert any("response_format" in note for note in item.notes)
    assert len(bodies) == 2


def test_probe_does_not_treat_exceeded_as_a_seed_rejection() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(400, text="rate limit exceeded")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    item = probe_profile(
        "deepseek-flash",
        make_settings(),
        make_profiles(),
        http_client=client,
    )

    assert item.ready is False
    assert len(bodies) == 1


def test_probe_reports_a_missing_credential() -> None:
    item = probe_profile(
        "deepseek-flash",
        make_settings(deepseek_api_key=None),
        make_profiles(),
    )

    assert item.ready is False
    assert item.chat_completions is False
    assert "DEEPSEEK_API_KEY" in (item.error or "")


def test_probe_reports_an_http_failure() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    item = probe_profile(
        "deepseek-flash",
        make_settings(),
        make_profiles(),
        http_client=client,
    )

    assert item.ready is False
    assert "HTTP 500" in (item.error or "")


def test_write_matrix_is_stable_json(tmp_path: Path) -> None:
    bodies: list[dict[str, Any]] = []
    client = httpx.Client(
        transport=httpx.MockTransport(make_handler(bodies))
    )
    matrix = probe_all(
        ["deepseek-flash"],
        settings=make_settings(),
        profiles=make_profiles(),
        http_client=client,
    )
    target = tmp_path / "reports" / "capability-matrix.json"

    write_matrix(matrix, target)

    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["profiles"][0]["profile"] == "deepseek-flash"
    assert payload["profiles"][0]["chat_completions"] is True
    assert payload["profiles"][0]["json_mode"] is True
