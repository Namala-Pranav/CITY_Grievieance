"""Selects the vision provider from configuration."""
from __future__ import annotations

from functools import lru_cache

from ..config import get_settings
from .base import CivicVisionProvider
from .followup import FollowUpProvider, TemplateFollowUpProvider
from .mock_provider import MockVisionProvider


@lru_cache
def get_provider() -> CivicVisionProvider:
    settings = get_settings()
    provider = settings.ai_provider.lower()

    if provider == "anthropic":
        from .anthropic_provider import AnthropicVisionProvider

        return AnthropicVisionProvider(
            api_key=settings.anthropic_api_key,
            model=settings.ai_model,
        )

    if provider != "mock":
        raise ValueError(
            f"Unknown AI_PROVIDER {settings.ai_provider!r}. Supported: 'mock', 'anthropic'."
        )

    return MockVisionProvider()


@lru_cache
def get_followup_provider() -> FollowUpProvider:
    """Follow-up drafting. Falls back to the template provider, which -- unlike the mock
    vision provider -- produces text that is genuinely fit to send."""
    settings = get_settings()

    if settings.ai_provider.lower() == "anthropic":
        from .followup import AnthropicFollowUpProvider

        return AnthropicFollowUpProvider(
            api_key=settings.anthropic_api_key,
            model=settings.ai_model,
        )

    return TemplateFollowUpProvider()
