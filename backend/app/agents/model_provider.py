"""LLM provider factory for Strands Agents (zero AWS Cloud Bedrock dependency).

Supports:
- gemini: Google Gemini via strands.models.gemini.GeminiModel
- mock: Returns None so callers run the deterministic fallback pipeline
"""

from dataclasses import dataclass
from strands.models.gemini import GeminiModel
from strands.models.model import Model

from app.config import Settings


@dataclass
class ProviderSelection:
    """Selected Strands Model instance or fallback reason."""

    provider_name: str  # "gemini" | "mock_fallback"
    model_id: str
    model: Model | None
    fallback_reason: str | None = None


def build_strands_model(settings: Settings) -> ProviderSelection:
    """Instantiate the configured Strands model provider without hardcoding keys."""
    provider = settings.llm_provider.strip().lower()

    if provider == "gemini":
        api_key = settings.llm_api_key.strip()
        if not api_key:
            return ProviderSelection(
                provider_name="mock_fallback",
                model_id="deterministic-fallback",
                model=None,
                fallback_reason=(
                    "LLM_PROVIDER=gemini is set, but LLM_API_KEY is empty in .env. "
                    "Running deterministic fallback brief."
                ),
            )
        raw_model_id = settings.llm_model_id.strip() or "gemini-2.5-flash"
        model_id = raw_model_id.removeprefix("models/").strip().lower().replace(" ", "-")
        model = GeminiModel(
            client_args={"api_key": api_key},
            model_id=model_id,
            params={"temperature": 0.2},
        )
        return ProviderSelection(
            provider_name="gemini",
            model_id=model_id,
            model=model,
        )

    return ProviderSelection(
        provider_name="mock_fallback",
        model_id="deterministic-fallback",
        model=None,
        fallback_reason=f"LLM_PROVIDER is set to '{provider}'; running deterministic fallback.",
    )
