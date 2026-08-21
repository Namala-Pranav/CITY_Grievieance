"""Selects the vision provider from configuration."""
from __future__ import annotations

from functools import lru_cache

from ..config import get_settings
from .base import CivicVisionProvider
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
