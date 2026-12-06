"""Model clients and identifier handling."""

from spirit_study.llm.model_id import strip_model_markers
from spirit_study.llm.openai_compat import (
    OpenAICompatibleClient,
    ProviderError,
    ProviderRefusedError,
)

__all__ = [
    "OpenAICompatibleClient",
    "ProviderError",
    "ProviderRefusedError",
    "strip_model_markers",
]
