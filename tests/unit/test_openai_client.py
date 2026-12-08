from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from spirit_study.config.env import Settings
from spirit_study.config.registry import ModelProfile
from spirit_study.contracts.llm import LLMMessage, LLMRequest
from spirit_study.llm.openai_compat import (
    OpenAICompatibleClient,
    ProviderError,
    ProviderRefusedError,
)


def make_settings(deepseek_api_key: str | None = "secret") -> Settings:
    """Build settings with one resolvable credential."""
    return Settings(
        deepseek_api_key=deepseek_api_key,
        gemini_api_key=None,
        openrouter_api_key=None,
        deepseek_base_url="https://example.test/v1",
        gemini_base_url="https://example.test/v1",
    )


def make_profile(model: str = "deepseek-flash[1m]") -> ModelProfile:
    """Build one cheap profile with a marker in its model id."""
    return ModelProfile(
        name="deepseek-flash",
        provider="openai_compat",
        base_url="https://example.test/v1",
        model=model,
        api_key_env="DEEPSEEK_API_KEY",
        context_window=1000,
        input_price_per_mtok=1.0,
        output_price_per_mtok=2.0,
    )


def make_request() -> LLMRequest:
    """Build one analyst request."""
    return LLMRequest(
        task="analyst",
        messages=[LLMMessage(role="user", content="Return JSON.")],
        metadata={"pack_id": "pack-001"},
    )


def make_client(
    handler: Any,
    *,
    api_key: str | None = "secret",
    **options: Any,
) -> OpenAICompatibleClient:
    """Build a client backed by an in-memory transport."""
    return OpenAICompatibleClient(
        settings=make_settings(api_key),
        profiles={"deepseek-flash": make_profile()},
        roles={
            "analyst": "deepseek-flash",
            "synthesis": "deepseek-flash",
            "verification": "deepseek-flash",
        },
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        retry_backoff_seconds=0.0,
        **options,
    )


def completion_response(
    content: str = '{"ok": true}',
    *,
    prompt_tokens: int = 10,
    completion_tokens: int = 5,
) -> httpx.Response:
    """Build a successful chat-completions response."""
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": content}}],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            },
        },
    )


def test_stream_complete_accumulates_deltas_and_usage() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            text=(
                'data: {"choices":[{"delta":{"content":"{\\"ok\\":"}}]}\n\n'
                'data: {"choices":[{"delta":{"content":"true}"},'
                '"finish_reason":"stop"}],"usage":{"prompt_tokens":10,'
                '"completion_tokens":5}}\n\n'
                "data: [DONE]\n\n"
            ),
            headers={"content-type": "text/event-stream"},
        )

    deltas: list[tuple[str, str]] = []
    response = make_client(handler).stream_complete(
        make_request(), lambda text, channel: deltas.append((channel, text))
    )

    assert captured["body"]["stream"] is True
    assert response.text == '{"ok":true}'
    assert response.usage.input_tokens == 10
    assert response.usage.output_tokens == 5
    assert [item[1] for item in deltas] == ['{"ok":', "true}"]


def test_client_strips_model_markers_and_meters_usage() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        captured["url"] = str(request.url)
        return completion_response()

    response = make_client(handler).complete(make_request())

    assert captured["url"] == "https://example.test/v1/chat/completions"
    assert captured["body"]["model"] == "deepseek-flash"
    assert captured["body"]["response_format"] == {"type": "json_object"}
    assert captured["body"]["temperature"] == 0
    assert response.text == '{"ok": true}'
    assert response.model_profile == "deepseek-flash"
    assert response.usage.calls == 1
    assert response.usage.input_tokens == 10
    assert response.usage.output_tokens == 5
    assert response.usage.estimated_cost_usd == pytest.approx(0.00002)


def test_client_maps_budget_refusal() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(402, text="insufficient_quota: top up the account")

    with pytest.raises(ProviderRefusedError, match="out of budget"):
        make_client(handler).complete(make_request())


def test_client_maps_rate_limit_with_quota_wording_to_refusal() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="You exceeded your current quota")

    with pytest.raises(ProviderRefusedError):
        make_client(handler).complete(make_request())


def test_client_maps_generic_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    with pytest.raises(ProviderError) as captured:
        make_client(handler).complete(make_request())

    assert not isinstance(captured.value, ProviderRefusedError)
    assert captured.value.status_code == 500


def test_client_rejects_reasoning_only_reply() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "reasoning_content": "thinking...",
                        }
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            },
        )

    with pytest.raises(ProviderError, match="max_tokens"):
        make_client(handler).complete(make_request())


def test_client_reports_truncation_clearly() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": '{"findings": ['},
                        "finish_reason": "length",
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    with pytest.raises(ProviderError, match="truncated by max_tokens"):
        make_client(handler).complete(make_request())


def test_client_retries_transient_errors() -> None:
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(503, text="high demand")
        return completion_response()

    response = make_client(handler).complete(make_request())

    assert len(calls) == 3
    assert response.text == '{"ok": true}'


def test_client_does_not_retry_budget_refusal() -> None:
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(402, text="insufficient_quota")

    with pytest.raises(ProviderRefusedError):
        make_client(handler).complete(make_request())

    assert len(calls) == 1


def test_client_gives_up_after_max_retries() -> None:
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503, text="high demand")

    with pytest.raises(ProviderError) as captured:
        make_client(handler, max_retries=2).complete(make_request())

    assert len(calls) == 3
    assert not isinstance(captured.value, ProviderRefusedError)


def test_client_retries_without_json_mode_when_rejected() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "response_format" in body:
            return httpx.Response(400, text="response_format is not supported")
        return completion_response('{"ok": true}')

    response = make_client(handler).complete(make_request())

    assert len(bodies) == 2
    assert "response_format" in bodies[0]
    assert "response_format" not in bodies[1]
    assert response.text == '{"ok": true}'


def test_client_requires_a_credential() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return completion_response()

    client = make_client(handler, api_key=None)

    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        client.complete(make_request())
