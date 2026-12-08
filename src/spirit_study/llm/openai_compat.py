"""OpenAI-compatible chat completions client used by every driver."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

import httpx

from spirit_study.config.env import Settings, load_settings
from spirit_study.config.pricing import estimate_cost
from spirit_study.config.registry import (
    ModelProfile,
    ResolvedModel,
    load_profiles,
    load_roles,
    resolve,
)
from spirit_study.contracts.llm import (
    LLMRequest,
    LLMResponse,
    StreamingUnsupportedError,
)
from spirit_study.contracts.result import Usage
from spirit_study.llm.model_id import strip_model_markers

DEFAULT_MAX_TOKENS = 65536
DEFAULT_TIMEOUT_SECONDS = 120.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_BACKOFF_SECONDS = 2.0
RETRY_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}
BUDGET_STATUS_CODES = {402}
BUDGET_BODY_MARKERS = (
    "insufficient_quota",
    "insufficient quota",
    "exceeded your current quota",
    "insufficient balance",
    "billing",
)


class ProviderError(RuntimeError):
    """A provider returned an error response."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        body: str = "",
    ):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class ProviderRefusedError(ProviderError):
    """The provider refused the call, typically because the account is out of budget."""


def chat_completions_url(base_url: str) -> str:
    """Return the chat-completions URL for an OpenAI-compatible base URL."""
    return f"{base_url.rstrip('/')}/chat/completions"


def auth_headers(api_key: str) -> dict[str, str]:
    """Return the bearer-token headers for one API key."""
    return {"Authorization": f"Bearer {api_key}"}


def build_request_body(
    profile: ModelProfile,
    request: LLMRequest,
    max_tokens: int,
    json_mode: bool,
) -> dict[str, Any]:
    """Build the JSON body for one chat-completions request."""
    body: dict[str, Any] = {
        "model": strip_model_markers(profile.model),
        "messages": [message.model_dump() for message in request.messages],
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    body.update(profile.extra_body)
    return body


def ensure_complete(payload: dict[str, Any]) -> None:
    """Raise when the provider truncated the reply at the token limit.

    Args:
        payload: A decoded chat-completions response.

    Raises:
        ProviderError: The first choice finished because it hit ``max_tokens``.
    """
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        return
    if choices[0].get("finish_reason") == "length":
        raise ProviderError(
            "model output was truncated by max_tokens; increase the limit"
        )


def extract_text(payload: dict[str, Any]) -> str:
    """Return the first message's text, rejecting reasoning-only replies."""
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ProviderError("provider returned no choices")
    message = choices[0].get("message") or {}
    content = message.get("content")
    text = str(content) if content is not None else ""
    if text.strip():
        return text
    if message.get("reasoning_content"):
        raise ProviderError(
            "model returned reasoning but no visible content; increase max_tokens"
        )
    return text


def parse_usage(payload: dict[str, Any], profile: ModelProfile) -> Usage:
    """Extract token usage and estimate its cost."""
    raw = payload.get("usage") or {}
    input_tokens = int(raw.get("prompt_tokens") or raw.get("input_tokens") or 0)
    output_tokens = int(raw.get("completion_tokens") or raw.get("output_tokens") or 0)
    return Usage(
        calls=1,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=estimate_cost(profile, input_tokens, output_tokens),
    )


def estimate_stream_usage(
    prompt: str, output: str, profile: ModelProfile
) -> Usage:
    """Estimate usage when a streaming provider omits the usage block."""
    input_tokens = max(1, len(prompt) // 4)
    output_tokens = max(1, len(output) // 4)
    return Usage(
        calls=1,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=estimate_cost(profile, input_tokens, output_tokens),
    )


def _is_budget_refusal(response: httpx.Response) -> bool:
    """Return whether a response indicates an exhausted account budget."""
    if response.status_code in BUDGET_STATUS_CODES:
        return True
    if response.status_code not in {403, 429}:
        return False
    lowered = response.text.lower()
    return any(marker in lowered for marker in BUDGET_BODY_MARKERS)


def _response_error(response: httpx.Response) -> ProviderError:
    """Convert a failed HTTP response into a typed provider error."""
    detail = response.text[:500]
    if _is_budget_refusal(response):
        return ProviderRefusedError(
            "provider refused the call (HTTP "
            f"{response.status_code}); the account may be out of budget or rate-limited. "
            f"Provider said: {detail}",
            status_code=response.status_code,
            body=detail,
        )
    return ProviderError(
        f"provider returned HTTP {response.status_code}: {detail}",
        status_code=response.status_code,
        body=detail,
    )


def _json_payload(response: httpx.Response) -> dict[str, Any]:
    """Parse a response body as a JSON object."""
    try:
        payload = response.json()
    except ValueError as exc:
        raise ProviderError(
            "provider returned invalid JSON",
            status_code=response.status_code,
            body=response.text[:500],
        ) from exc
    if not isinstance(payload, dict):
        raise ProviderError(
            "provider returned a non-object JSON payload",
            status_code=response.status_code,
            body=response.text[:500],
        )
    return payload


class OpenAICompatibleClient:
    """Send structured requests to the profile assigned to each task."""

    def __init__(
        self,
        settings: Settings | None = None,
        profiles: dict[str, ModelProfile] | None = None,
        roles: dict[str, str | list[str]] | None = None,
        *,
        http_client: httpx.Client | None = None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        json_mode: bool = True,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_backoff_seconds: float = DEFAULT_RETRY_BACKOFF_SECONDS,
    ):
        self.settings = settings or load_settings()
        self.profiles = profiles or load_profiles()
        self.roles = roles or load_roles()
        self.max_tokens = max_tokens
        self.json_mode = json_mode
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self._http = http_client or httpx.Client(timeout=timeout)

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Send one request and return text plus metered usage."""
        profile_name = self.roles.get(request.task)
        if not isinstance(profile_name, str):
            raise ProviderError(
                f"no model profile assigned to task {request.task!r}"
            )
        resolved = resolve(profile_name, self.settings, self.profiles)
        body = build_request_body(
            resolved.profile, request, self.max_tokens, self.json_mode
        )
        response = self._post_with_retry(resolved, body)
        if (
            response.status_code >= 400
            and body.get("response_format")
            and "response_format" in response.text
        ):
            body.pop("response_format")
            response = self._post_with_retry(resolved, body)
        if response.status_code >= 400:
            raise _response_error(response)
        payload = _json_payload(response)
        ensure_complete(payload)
        return LLMResponse(
            text=extract_text(payload),
            usage=parse_usage(payload, resolved.profile),
            model_profile=profile_name,
        )

    def stream_complete(
        self,
        request: LLMRequest,
        on_delta: Callable[[str, str], None],
    ) -> LLMResponse:
        """Stream one completion, sending text deltas to ``on_delta``.

        Args:
            request: The structured request.
            on_delta: Receives ``(text, channel)`` for content and reasoning chunks.

        Returns:
            The accumulated reply and usage.

        Raises:
            StreamingUnsupportedError: The provider rejected the streaming request.
        """
        profile_name = self.roles.get(request.task)
        if not isinstance(profile_name, str):
            raise ProviderError(
                f"no model profile assigned to task {request.task!r}"
            )
        resolved = resolve(profile_name, self.settings, self.profiles)
        body = build_request_body(
            resolved.profile, request, self.max_tokens, self.json_mode
        )
        body["stream"] = True
        body["stream_options"] = {"include_usage": True}
        prompt = "\n".join(message.content for message in request.messages)
        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        usage_payload: dict[str, Any] | None = None
        finish_reason: str | None = None
        try:
            with self._http.stream(
                "POST",
                chat_completions_url(resolved.profile.base_url),
                headers=auth_headers(resolved.api_key),
                json=body,
            ) as response:
                if response.status_code >= 400:
                    response.read()
                    if (
                        response.status_code in {400, 404, 405, 422}
                        or response.status_code in RETRY_STATUS_CODES
                        or response.status_code >= 500
                    ):
                        raise StreamingUnsupportedError(
                            f"provider rejected streaming (HTTP {response.status_code})"
                        )
                    raise _response_error(response)
                for raw_line in response.iter_lines():
                    line = (
                        raw_line.decode("utf-8", errors="replace")
                        if isinstance(raw_line, bytes)
                        else raw_line
                    )
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(chunk.get("usage"), dict):
                        usage_payload = chunk["usage"]
                    for choice in chunk.get("choices") or []:
                        delta = choice.get("delta") or {}
                        reasoning = delta.get("reasoning_content")
                        if reasoning:
                            reasoning_parts.append(str(reasoning))
                            on_delta(str(reasoning), "reasoning")
                        content = delta.get("content")
                        if isinstance(content, list):
                            content = "".join(
                                str(part.get("text", ""))
                                for part in content
                                if isinstance(part, dict)
                            )
                        if content:
                            content_parts.append(str(content))
                            on_delta(str(content), "content")
                        if choice.get("finish_reason"):
                            finish_reason = str(choice["finish_reason"])
        except httpx.HTTPError as exc:
            raise StreamingUnsupportedError(
                f"streaming request failed: {exc}"
            ) from exc
        if not content_parts and not reasoning_parts:
            raise StreamingUnsupportedError(
                "provider returned no streaming deltas"
            )
        text = "".join(content_parts)
        if not text.strip() and reasoning_parts:
            raise ProviderError(
                "model returned reasoning but no visible content; increase max_tokens"
            )
        if finish_reason == "length":
            raise ProviderError(
                "model output was truncated by max_tokens; increase the limit"
            )
        usage = (
            parse_usage({"usage": usage_payload}, resolved.profile)
            if usage_payload is not None
            else estimate_stream_usage(prompt, text, resolved.profile)
        )
        return LLMResponse(text=text, usage=usage, model_profile=profile_name)

    def _post(
        self, resolved: ResolvedModel, body: dict[str, Any]
    ) -> httpx.Response:
        """Post one request body to the resolved endpoint."""
        return self._http.post(
            chat_completions_url(resolved.profile.base_url),
            headers=auth_headers(resolved.api_key),
            json=body,
        )

    def _post_with_retry(
        self, resolved: ResolvedModel, body: dict[str, Any]
    ) -> httpx.Response:
        """Post with bounded exponential backoff for transient failures."""
        response = self._post(resolved, body)
        attempt = 0
        while attempt < self.max_retries and self._should_retry(response):
            delay = self.retry_backoff_seconds * (2**attempt)
            if delay > 0:
                time.sleep(delay)
            response = self._post(resolved, body)
            attempt += 1
        return response

    @staticmethod
    def _should_retry(response: httpx.Response) -> bool:
        """Return whether a response is a transient, non-budget failure."""
        if _is_budget_refusal(response):
            return False
        return response.status_code in RETRY_STATUS_CODES

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._http.close()

    def __enter__(self) -> OpenAICompatibleClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
