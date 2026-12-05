"""Token cost calculation for a model profile."""

from spirit_study.config.registry import ModelProfile

TOKENS_PER_MILLION = 1_000_000


def estimate_cost(profile: ModelProfile, input_tokens: int, output_tokens: int) -> float:
    """Return the estimated USD cost of a call."""
    return (
        input_tokens / TOKENS_PER_MILLION * profile.input_price_per_mtok
        + output_tokens / TOKENS_PER_MILLION * profile.output_price_per_mtok
    )
