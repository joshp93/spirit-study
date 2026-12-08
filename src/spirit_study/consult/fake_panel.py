"""A deterministic panel runner for offline tests."""

from __future__ import annotations

from spirit_study.contracts.consultation import PanelRequest, PanelResult


class FakePanelRunner:
    """A panel that returns a fixed, auditable transcript without a network call."""

    name = "fake"
    participants = ("gemini-flash", "deepseek-pro", "qwen-max")

    def run(self, request: PanelRequest) -> PanelResult:
        """Return a deterministic consultation result."""
        question_id = request.question.question_id
        transcript = [
            {
                "speaker": "gemini-flash",
                "content": f"Evidence check for question {question_id}.",
            },
            {
                "speaker": "deepseek-pro",
                "content": f"Synthesis view for question {question_id}.",
            },
            {
                "speaker": "qwen-max",
                "content": f"Devil's advocate challenge for question {question_id}.",
            },
        ]
        return PanelResult(
            participants=list(self.participants),
            model_profiles=list(self.participants),
            transcript=transcript,
            conclusion=(
                f"Offline consultation conclusion for {question_id}: the cited "
                "evidence is sufficient for a provisional answer."
            ),
            confidence="medium",
            dissent=[],
        )
