"""Select the explanation provider from settings."""

from __future__ import annotations

from app.core.config import Settings
from app.core.exceptions import VerityError
from app.integrations.llm.openai_compatible import OpenAICompatibleProvider
from app.integrations.llm.template import TemplateExplanationProvider


def build_explanation_provider(settings: Settings):
    if settings.llm_provider == "template":
        return TemplateExplanationProvider()
    if settings.llm_provider == "openai_compatible":
        if not settings.llm_base_url or not settings.llm_api_key or not settings.llm_model:
            raise VerityError(
                "openai_compatible requires VERITY_LLM_BASE_URL, VERITY_LLM_API_KEY, and VERITY_LLM_MODEL."
            )
        return OpenAICompatibleProvider(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
    raise VerityError(f"Unknown explanation provider '{settings.llm_provider}'.")
