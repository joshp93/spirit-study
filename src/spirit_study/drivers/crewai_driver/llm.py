"""A deterministic CrewAI LLM that dispatches a single tool call."""

from __future__ import annotations

from typing import Any

from crewai.llms.base_llm import BaseLLM

FINAL_ANSWER = "Stage complete."
TOOL_RESULT_ROLE = "tool"
TOOL_CALL_ID = "crewai-stage-call"


class DeterministicCrewLLM(BaseLLM):
    """Ask for the agent's bound tool once, then finish.

    Each CrewAI agent carries exactly one tool. On the first turn this adapter
    requests that tool; once a tool result is present it returns a final answer.
    It never contacts a provider, so model work stays on the StageOps LLM client.
    """

    def supports_function_calling(self) -> bool:
        """Report native tool-calling support to CrewAI.

        Returns:
            Always ``True`` because the adapter emits tool calls directly.
        """
        return True

    def call(
        self,
        messages: str | list[Any],
        tools: list[dict[str, Any]] | None = None,
        callbacks: list[Any] | None = None,
        available_functions: dict[str, Any] | None = None,
        from_task: Any | None = None,
        from_agent: Any | None = None,
        response_model: type[Any] | None = None,
    ) -> Any:
        """Return the bound tool call, or a final answer after its result.

        Args:
            messages: Conversation accumulated by the agent executor.
            tools: OpenAI-style tool schemas supplied by CrewAI.
            callbacks: Unused callback hooks.
            available_functions: Unused callable mapping.
            from_task: Unused task context.
            from_agent: Unused agent context.
            response_model: Unused structured-output model.

        Returns:
            A one-item tool-call list before the first tool result, otherwise a
            final-answer string.
        """
        del callbacks, available_functions, from_task, from_agent, response_model
        if tools and not _has_tool_result(messages):
            return [_tool_call(tools[0])]
        return FINAL_ANSWER


def _has_tool_result(messages: str | list[Any]) -> bool:
    """Report whether the conversation already contains a tool result.

    Args:
        messages: Conversation messages in any CrewAI-supported shape.

    Returns:
        ``True`` when a tool message is present.
    """
    if isinstance(messages, str):
        return False
    return any(_role(message) == TOOL_RESULT_ROLE for message in messages)


def _role(message: Any) -> Any:
    """Read a message role from a mapping or object.

    Args:
        message: One conversation message.

    Returns:
        The message role, or ``None`` when absent.
    """
    if isinstance(message, dict):
        return message.get("role")
    return getattr(message, "role", None)


def _tool_call(tool: dict[str, Any]) -> dict[str, Any]:
    """Build an OpenAI-style tool call for one tool schema.

    Args:
        tool: A tool schema supplied by CrewAI.

    Returns:
        A one-call payload accepted by the agent executor.
    """
    return {
        "id": TOOL_CALL_ID,
        "type": "function",
        "function": {"name": _tool_name(tool), "arguments": "{}"},
    }


def _tool_name(tool: dict[str, Any]) -> str:
    """Read the function name from a tool schema.

    Args:
        tool: A tool schema supplied by CrewAI.

    Returns:
        The sanitised function name.
    """
    function = tool.get("function", {})
    if isinstance(function, dict):
        return str(function.get("name", ""))
    return str(getattr(function, "name", ""))
