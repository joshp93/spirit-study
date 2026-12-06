"""AG2 Classic implementation of the bounded consultation panel."""

from __future__ import annotations

import json
import re
from typing import Any

from spirit_study.config.env import Settings, load_settings
from spirit_study.config.registry import load_profiles, resolve
from spirit_study.contracts.consultation import PanelRequest, PanelResult

PARTICIPANTS = (
    ("evidence-check", "gemini-flash"),
    ("synthesis-view", "deepseek-pro"),
    ("devils-advocate", "qwen-max"),
)

SYSTEM_MESSAGES = {
    "evidence-check": (
        "You are the evidence checker. Cite the question's evidence and state whether "
        "it supports the proposed reading. Be concise."
    ),
    "synthesis-view": (
        "You are the synthesis-family voice. Propose the most defensible answer and "
        "say how it should be written into a definition. Be concise."
    ),
    "devils-advocate": (
        "You are the devil's advocate. Challenge the framing, name the strongest "
        "alternative reading, and explain what evidence would change your mind. Be "
        "concise; do not vote."
    ),
}

JSON_BLOCK = re.compile(r"\{.*\}", re.S)


def _llm_config(profile_name: str, settings: Settings, max_tokens: int) -> Any:
    """Build an AG2 LLM config for one model profile."""
    from autogen import LLMConfig

    resolved = resolve(profile_name, settings, load_profiles())
    profile = resolved.profile
    config: dict[str, object] = {
        "api_type": "openai",
        "model": profile.model,
        "api_key": resolved.api_key,
        "base_url": profile.base_url,
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    if profile.extra_body:
        config["extra_body"] = profile.extra_body
    return LLMConfig(config)


def _extract_json(text: str) -> dict[str, object] | None:
    """Extract the first JSON object from a model reply."""
    match = JSON_BLOCK.search(text)
    if match is None:
        return None
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _content(reply: object) -> str:
    """Extract text from an AG2 reply."""
    if isinstance(reply, dict):
        value = reply.get("content")
        return str(value) if value is not None else ""
    return str(reply or "")


class AG2PanelRunner:
    """Run the three-role consultation panel with AG2 Classic."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or load_settings()

    def run(self, request: PanelRequest) -> PanelResult:
        """Debate one question and return a bounded transcript and conclusion."""
        try:
            from autogen import ConversableAgent, GroupChat, GroupChatManager
        except ImportError as exc:
            raise RuntimeError(
                "AG2 Classic is not installed. Run with Python 3.13 and the ag2 "
                "extra: uv run --python 3.13 --extra ag2 ss consult serve ..."
            ) from exc

        configs = {
            profile_name: _llm_config(profile_name, self.settings, request.max_tokens)
            for _name, profile_name in PARTICIPANTS
        }
        agents = [
            ConversableAgent(
                name=name,
                system_message=SYSTEM_MESSAGES[name],
                llm_config=configs[profile_name],
                human_input_mode="NEVER",
            )
            for name, profile_name in PARTICIPANTS
        ]
        group_chat = GroupChat(
            agents=agents,
            messages=[],
            max_round=request.max_turns,
            speaker_selection_method="round_robin",
        )
        manager = GroupChatManager(
            groupchat=group_chat,
            llm_config=configs["deepseek-pro"],
        )
        question = request.question
        evidence = "; ".join(ref.ref for ref in question.evidence_refs) or "none"
        prompt = (
            f"Question: {question.why_it_matters}\n"
            f"Complexity: {question.complexity}\n"
            f"Analyst confidence: {question.confidence}\n"
            f"Evidence references: {evidence}\n\n"
            "Debate the question in at most a few turns. The evidence checker speaks "
            "first, then the synthesiser, then the devil's advocate. At the end, the "
            "moderator will ask for a structured conclusion."
        )
        agents[0].initiate_chat(
            manager, message=prompt, clear_history=True, silent=True
        )
        transcript = [
            {
                "speaker": str(message.get("name", "")),
                "content": str(message.get("content", "")),
            }
            for message in group_chat.messages
        ]

        summariser = ConversableAgent(
            name="summariser",
            system_message=(
                "Return JSON only. Summarise the debate as "
                '{"conclusion": "...", "confidence": "high|medium|low", '
                '"dissent": ["..."]}. Do not add evidence that is not in the transcript.'
            ),
            llm_config=configs["deepseek-pro"],
            human_input_mode="NEVER",
        )
        summary_prompt = (
            "Debate transcript:\n"
            + "\n".join(f"{item['speaker']}: {item['content']}" for item in transcript)
            + "\n\nReturn the JSON conclusion."
        )
        reply = summariser.generate_reply(
            messages=[{"role": "user", "content": summary_prompt}]
        )
        payload = _extract_json(_content(reply))
        if payload is None:
            conclusion = transcript[-1]["content"] if transcript else "No conclusion."
            confidence = "low"
            dissent: list[str] = []
        else:
            conclusion = str(payload.get("conclusion", "No conclusion."))
            raw_confidence = str(payload.get("confidence", "low"))
            confidence = (
                raw_confidence
                if raw_confidence in {"high", "medium", "low"}
                else "low"
            )
            raw_dissent = payload.get("dissent", [])
            dissent = (
                [str(item) for item in raw_dissent]
                if isinstance(raw_dissent, list)
                else []
            )
        return PanelResult(
            participants=[name for name, _profile in PARTICIPANTS],
            model_profiles=[profile for _name, profile in PARTICIPANTS],
            transcript=transcript,
            conclusion=conclusion,
            confidence=confidence,  # type: ignore[arg-type]
            dissent=dissent,
        )
