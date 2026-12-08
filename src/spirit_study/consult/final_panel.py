"""The post-driver final panel that reviews a candidate definition."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Protocol

from spirit_study.config.env import Settings, load_settings
from spirit_study.config.registry import load_roles
from spirit_study.contracts.events import EventSink
from spirit_study.contracts.panel import (
    DefinitionReviewRequest,
    FinalPanelResult,
)


class FinalPanelRunner(Protocol):
    """A runner that reviews one definition."""

    name: str

    def review(self, request: DefinitionReviewRequest) -> FinalPanelResult:
        """Return a structured review."""
        ...


class FakeFinalPanelRunner:
    """A deterministic final panel for offline tests."""

    name = "fake"

    def review(self, request: DefinitionReviewRequest) -> FinalPanelResult:
        """Return a fixed review that accepts the definition with a caveat."""
        definition = request.definition
        findings = [finding.finding_id for finding in request.findings]
        return FinalPanelResult(
            participants=["evidence-check", "synthesis-view", "devils-advocate"],
            model_profiles=["fake-evidence", "fake-synthesis", "fake-advocate"],
            transcript=[
                {
                    "speaker": "evidence-check",
                    "content": (
                        f"The definition {definition.definition_id} cites "
                        f"{len(definition.supporting_findings)} findings."
                    ),
                },
                {
                    "speaker": "synthesis-view",
                    "content": (
                        "The cited findings support the stated scope; the wording "
                        "remains a candidate rather than a lexical definition."
                    ),
                },
                {
                    "speaker": "devils-advocate",
                    "content": (
                        f"Check that the {len(findings)} findings cover the "
                        "negative and exceptional cases, not only the prototypes."
                    ),
                },
            ],
            verdict="accept_with_concerns",
            confidence="medium",
            concerns=["The panel is an offline fixture; its judgement is structural only."],
            dissent=[],
            summary=(
                "Offline fixture: the definition is structurally traceable to its "
                "cited findings. This is not a research judgement."
            ),
        )


def _profile_list(roles: dict[str, str | list[str]]) -> list[str]:
    """Return the configured final-panel profiles."""
    raw = roles.get("panel")
    if isinstance(raw, list):
        values = [str(item) for item in raw if isinstance(item, str) and item]
    elif isinstance(raw, str):
        values = [raw]
    else:
        values = []
    if not values:
        values = ["deepseek-pro", "gemini-flash", "qwen-max"]
    challenge = roles.get("devil_advocate")
    if isinstance(challenge, str) and challenge not in values:
        values.append(challenge)
    return values


class AG2FinalPanelRunner:
    """Run the final panel with AG2 Classic across the configured model families."""

    name = "ag2"

    def __init__(
        self,
        settings: Settings | None = None,
        events: EventSink | None = None,
    ):
        self.settings = settings or load_settings()
        self.roles = load_roles()
        self.events = events

    def _emit(self, kind: str, **data: Any) -> None:
        """Report one panel event when a sink is configured."""
        if self.events is not None:
            self.events.emit(kind, **data)

    def review(self, request: DefinitionReviewRequest) -> FinalPanelResult:
        """Debate the definition and return a structured verdict."""
        try:
            from autogen import ConversableAgent, GroupChat, GroupChatManager
        except ImportError as exc:
            raise RuntimeError(
                "AG2 Classic is not installed. Run with Python 3.13 and the ag2 "
                "extra: uv run --python 3.13 --extra ag2 ss panel ... --runner ag2"
            ) from exc

        from spirit_study.consult.ag2_panel import (
            _content,
            _extract_json,
            _llm_config,
        )

        profiles = _profile_list(self.roles)
        agents = [
            ConversableAgent(
                name=f"panel-{profile}",
                system_message=(
                    "You are reviewing a candidate definition for the Spirit Study. "
                    "Check whether it is supported by the cited findings, whether it "
                    "overreaches its evidence, and what it omits. Be concise. Do not "
                    "introduce external evidence."
                ),
                llm_config=_llm_config(profile, self.settings, request.max_tokens),
                human_input_mode="NEVER",
            )
            for profile in profiles
        ]
        group_chat = GroupChat(
            agents=agents,
            messages=[],
            max_round=request.max_turns,
            speaker_selection_method="round_robin",
        )
        manager = GroupChatManager(
            groupchat=group_chat,
            llm_config=_llm_config(profiles[0], self.settings, request.max_tokens),
        )
        prompt = (
            "Review this candidate definition. Evidence is limited to the supplied "
            "findings, consultations and verification rounds.\n\n"
            f"Definition:\n{request.definition.model_dump_json(indent=2)}\n\n"
            "Findings (JSON):\n"
            + json.dumps(
                [item.model_dump(mode="json") for item in request.findings],
                sort_keys=True,
            )
            + "\n\nConsultations (JSON):\n"
            + json.dumps(
                [item.model_dump(mode="json") for item in request.consultations],
                sort_keys=True,
            )
            + "\n\nVerification rounds (JSON):\n"
            + json.dumps(
                [item.model_dump(mode="json") for item in request.verification_rounds],
                sort_keys=True,
            )
            + "\n\nUnresolved disputes:\n"
            + json.dumps(request.unresolved)
        )
        stop = threading.Event()
        seen = [0]

        def poll_messages() -> None:
            while not stop.is_set():
                messages = list(group_chat.messages)
                for message in messages[seen[0] :]:
                    self._emit(
                        "panel_message",
                        panel="final",
                        panel_id=f"panel:{request.definition.definition_id}",
                        speaker=str(message.get("name", "")),
                        text=str(message.get("content", "")),
                    )
                    seen[0] += 1
                time.sleep(0.2)

        poller = None
        if self.events is not None:
            poller = threading.Thread(target=poll_messages, daemon=True)
            poller.start()
        try:
            agents[0].initiate_chat(manager, message=prompt, clear_history=True, silent=True)
        finally:
            stop.set()
            if poller is not None:
                poller.join(timeout=2)
        transcript = [
            {
                "speaker": str(message.get("name", "")),
                "content": str(message.get("content", "")),
            }
            for message in group_chat.messages
        ]
        writer_role = self.roles.get("writer")
        synthesis_role = self.roles.get("synthesis")
        summary_profile = (
            writer_role
            if isinstance(writer_role, str)
            else synthesis_role
            if isinstance(synthesis_role, str)
            else profiles[0]
        )
        summariser = ConversableAgent(
            name="panel-summariser",
            system_message=(
                "Return JSON only with keys verdict, confidence, summary, concerns, "
                "dissent. verdict is accept, accept_with_concerns, revise or reject. "
                "confidence is high, medium or low. concerns and dissent are arrays "
                "of strings. Do not add evidence that is not in the transcript."
            ),
            llm_config=_llm_config(str(summary_profile), self.settings, request.max_tokens),
            human_input_mode="NEVER",
        )
        reply = summariser.generate_reply(
            messages=[
                {
                    "role": "user",
                    "content": "Debate transcript:\n"
                    + "\n".join(f"{item['speaker']}: {item['content']}" for item in transcript)
                    + "\n\nReturn the JSON verdict.",
                }
            ]
        )
        payload = _extract_json(_content(reply)) or {}
        verdict = str(payload.get("verdict", "accept_with_concerns"))
        if verdict not in {"accept", "accept_with_concerns", "revise", "reject"}:
            verdict = "accept_with_concerns"
        confidence = str(payload.get("confidence", "low"))
        if confidence not in {"high", "medium", "low"}:
            confidence = "low"
        concerns = payload.get("concerns", [])
        dissent = payload.get("dissent", [])
        return FinalPanelResult(
            participants=[f"panel-{profile}" for profile in profiles],
            model_profiles=profiles,
            transcript=transcript,
            verdict=verdict,  # type: ignore[arg-type]
            confidence=confidence,  # type: ignore[arg-type]
            concerns=([str(item) for item in concerns] if isinstance(concerns, list) else []),
            dissent=([str(item) for item in dissent] if isinstance(dissent, list) else []),
            summary=str(payload.get("summary", "No summary returned.")),
        )
