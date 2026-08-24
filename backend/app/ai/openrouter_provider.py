"""OpenRouter-backed providers for the interpreter and the follow-up drafter.

OpenRouter exposes an OpenAI-compatible chat-completions endpoint, so this talks to it
over plain httpx — already a dependency for the Nominatim calls — rather than pulling in
another SDK for one POST.

Three things about the default model (`stealth/ox-alpha`) shaped this file:

  * **Reasoning is mandatory on it and defaults to `max`.** Left alone, a classification
    would spend far more than the few-seconds budget the two-call report flow is designed
    around. `reasoning_effort` is pinned low, matching the Anthropic adapter's `effort`.
  * **It accepts images**, which the AI Civic Interpreter requires. Verified against
    `/api/v1/models`: input modalities are text, image and video.
  * **It is a stealth model** — an unreleased model published anonymously for evaluation.
    Those get withdrawn or renamed without notice, so `OPENROUTER_MODEL` is configurable
    and the provider interface means swapping back costs one env var.

JSON handling is deliberately belt-and-braces, and not hypothetically so: sent
`response_format: json_schema` with `strict: true` and all seven fields in `required`,
ox-alpha still returned an object with `title` absent. So the parser tolerates a fenced
or prose-wrapped object, and `_repair` fills the fields that can be filled honestly
rather than 502-ing a citizen's report over a missing label. See `_repair` for which
fields are deliberately left to fail.
"""
from __future__ import annotations

import base64
import json
import re

import httpx

from .base import ANALYSIS_SCHEMA, CATEGORIES, SYSTEM_PROMPT, CivicAnalysis, CivicVisionProvider
from .followup import (
    FOLLOWUP_SCHEMA,
    FollowUp,
    FollowUpContext,
    FollowUpProvider,
)
from .followup import SYSTEM_PROMPT as FOLLOWUP_SYSTEM_PROMPT

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "stealth/ox-alpha"

# Reasoning models can spend a long time before emitting the first token, and the report
# flow blocks a citizen on this call. Generous enough to survive a slow cold start.
TIMEOUT_SECONDS = 90.0

_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


def _extract_json(text: str) -> dict:
    """Parse the model's reply as JSON, tolerating a fence or surrounding prose.

    Strict schema mode should make this unnecessary. It is here because a stealth
    endpoint that ignores `response_format` would otherwise turn every report into a 502,
    and the failure is trivially recoverable.
    """
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    fenced = _FENCE.search(text)
    if fenced:
        try:
            return json.loads(fenced.group(1))
        except json.JSONDecodeError:
            pass

    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return json.loads(text[start : end + 1])

    raise ValueError(f"Model did not return JSON. First 200 chars: {text[:200]!r}")


class _OpenRouterClient:
    """Shared transport for both providers on this backend."""

    def __init__(self, api_key: str, model: str, base_url: str, referer: str, title: str) -> None:
        if not api_key:
            raise ValueError(
                "OPENROUTER_API_KEY is required when AI_PROVIDER=openrouter. "
                "Get one at https://openrouter.ai/keys."
            )
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            # OpenRouter uses these for attribution on its public leaderboards. Optional,
            # but sending them is the courteous default for a named app.
            "HTTP-Referer": referer,
            "X-Title": title,
        }

    async def complete(self, *, system: str, content: list | str, schema: dict, name: str) -> dict:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "max_tokens": 4096,
            # Reasoning is mandatory on ox-alpha and defaults to "max"; low keeps the
            # citizen-facing call inside its latency budget.
            "reasoning": {"effort": "low"},
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": schema},
            },
        }

        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.post(
                f"{self._base_url}/chat/completions", headers=self._headers, json=payload
            )

        if response.status_code != 200:
            # Surface OpenRouter's own message; "model not found" for a withdrawn stealth
            # model is the failure worth recognising instantly.
            raise RuntimeError(f"OpenRouter returned {response.status_code}: {response.text[:300]}")

        body = response.json()
        if "error" in body:
            raise RuntimeError(f"OpenRouter error: {body['error']}")

        choices = body.get("choices") or []
        if not choices:
            raise RuntimeError(f"OpenRouter returned no choices: {str(body)[:300]}")

        finish = choices[0].get("finish_reason")
        if finish == "content_filter":
            raise RuntimeError("The model declined to process this input.")

        message = choices[0].get("message") or {}
        text = message.get("content") or ""
        if not text.strip():
            raise RuntimeError(
                f"OpenRouter returned an empty message (finish_reason={finish!r}). "
                "On a reasoning model this usually means max_tokens was consumed by "
                "reasoning before any answer was emitted."
            )
        return _extract_json(text)


# Short, neutral titles derived from the category. Used only when the model omits `title`.
_TITLE_FROM_CATEGORY = {
    "pothole": "Pothole on a public road",
    "garbage": "Uncollected garbage",
    "streetlight": "Non-functional streetlight",
    "drainage": "Blocked or damaged drainage",
    "water_leakage": "Water supply leakage",
    "illegal_dumping": "Illegal dumping of waste",
    "broken_signal": "Non-functional traffic signal",
    "damaged_road": "Damaged road surface",
    "other": "Civic issue",
}


def _repair(data: dict) -> dict:
    """Fill in what a non-strict endpoint left out.

    Observed against stealth/ox-alpha: it advertises `response_format` support and was
    sent `strict: true` with all seven fields in `required`, and still returned an object
    with `title` absent. Pydantic then rejected the whole analysis and the citizen got a
    502 over a missing cosmetic field.

    Only fields that can be filled *honestly* are filled:

      * `category` off-list -> "other", which routes to the city's general grievance cell.
      * `title` missing -> derived from the category. It is a label, not a judgement.
      * `severity` missing -> "medium", the same default the priority scorer already uses
        for an unrecognised value.

    `confidence`, `description`, and `is_civic_issue` are deliberately NOT defaulted.
    Inventing a confidence number would be fabricating a metric the citizen is shown and
    asked to trust, and guessing `is_civic_issue` would decide on their behalf whether
    their report is valid. If those are missing the analysis genuinely failed, and a 502
    is the correct answer.
    """
    if data.get("category") not in CATEGORIES:
        data["category"] = "other"

    if not data.get("title"):
        data["title"] = _TITLE_FROM_CATEGORY[data["category"]]

    if not data.get("severity"):
        data["severity"] = "medium"

    return data


class OpenRouterVisionProvider(CivicVisionProvider):
    """AI Civic Interpreter over OpenRouter."""

    name = "openrouter"

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        referer: str = "https://askmycity.app",
        title: str = "AskMyCity",
    ) -> None:
        self._client = _OpenRouterClient(api_key, model, base_url, referer, title)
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

        encoded = base64.standard_b64encode(image_bytes).decode("utf-8")
        content = [
            {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{encoded}"}},
            {"type": "text", "text": " ".join(prompt_parts)},
        ]

        data = await self._client.complete(
            system=SYSTEM_PROMPT.format(categories=", ".join(CATEGORIES)),
            content=content,
            schema=ANALYSIS_SCHEMA,
            name="civic_analysis",
        )

        data.pop("provider", None)
        return CivicAnalysis(**_repair(data), provider=self.name)


class OpenRouterFollowUpProvider(FollowUpProvider):
    """AI Follow-up over OpenRouter. Same contract as the Anthropic and template ones."""

    name = "openrouter"

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        referer: str = "https://askmycity.app",
        title: str = "AskMyCity",
    ) -> None:
        self._client = _OpenRouterClient(api_key, model, base_url, referer, title)

    async def generate(self, ctx: FollowUpContext) -> FollowUp:
        facts = {
            "reference": ctx.reference,
            "title": ctx.title,
            "category": ctx.category_label,
            "description": ctx.description,
            "location": ctx.location,
            "authority": ctx.authority,
            "submission_channel": ctx.submission_channel,
            "reported_on": ctx.reported_on,
            "published_response_window_days": ctx.sla_days,
            "days_past_window": ctx.days_overdue,
            "citizens_affected": ctx.affected_count,
            "current_status": ctx.status_label,
        }

        data = await self._client.complete(
            system=FOLLOWUP_SYSTEM_PROMPT,
            content="Draft the follow-up using only these facts:\n" + json.dumps(facts, indent=2),
            schema=FOLLOWUP_SCHEMA,
            name="civic_follow_up",
        )
        data.pop("provider", None)
        return FollowUp(**data, provider=self.name)
