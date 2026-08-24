"""Claude-backed implementation of the AI Civic Interpreter.

Uses structured outputs so the response is guaranteed-valid JSON matching our
schema — no prompt-and-hope parsing, no regex over prose.
"""
from __future__ import annotations

import base64
import json

import anthropic

from .base import ANALYSIS_SCHEMA, CATEGORIES, SYSTEM_PROMPT, CivicAnalysis, CivicVisionProvider

# Safety classifiers can decline a request outright (HTTP 200, stop_reason "refusal").
# Street photography is exactly the kind of input that occasionally trips one, and a
# refused classification would surface to the citizen as a dead end. Server-side
# fallbacks re-route by refusal category, so we do not maintain a model list.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

class AnthropicVisionProvider(CivicVisionProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str = "claude-opus-5") -> None:
        # Passing api_key="" would shadow an `ant auth login` profile, so only
        # pass it when we actually have one.
        self._client = anthropic.AsyncAnthropic(api_key=api_key) if api_key else anthropic.AsyncAnthropic()
        self._model = model

    async def analyze(
        self,
        image_bytes: bytes,
        media_type: str,
        note: str | None = None,
        place_label: str | None = None,
    ) -> CivicAnalysis:
        prompt_parts = ["Identify the civic problem in this photograph."]
        if place_label:
            prompt_parts.append(f"Reported location: {place_label}.")
        if note:
            prompt_parts.append(f"The citizen added this note: {note!r}")

        response = await self._client.beta.messages.create(
            model=self._model,
            max_tokens=2048,
            system=SYSTEM_PROMPT.format(categories=", ".join(CATEGORIES)),
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": base64.standard_b64encode(image_bytes).decode("utf-8"),
                            },
                        },
                        {"type": "text", "text": " ".join(prompt_parts)},
                    ],
                }
            ],
            output_config={
                # `low` keeps classification inside the ~seconds budget the report
                # flow is designed around; raise it if accuracy needs the headroom.
                "effort": "low",
                "format": {"type": "json_schema", "schema": ANALYSIS_SCHEMA},
            },
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )

        if response.stop_reason == "refusal":
            raise RuntimeError("Vision model declined to analyse this image.")

        text = next(b.text for b in response.content if b.type == "text")
        return CivicAnalysis(**json.loads(text), provider=self.name)
