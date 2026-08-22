"""AI Follow-up — the second half of Civic SLA Watch.

The interpreter turns a photo into an issue; this turns a *stalled* issue into a
follow-up message the citizen can send themselves. Same provider split as the vision
side: `FollowUpProvider` is the contract, and nothing downstream knows which model (or
whether a model at all) produced the text.

Two rules this module exists to enforce:

  * It is only reachable when SLA Watch says the published window has actually passed.
    An always-available "nag the council" button is a different, worse product.
  * It never claims affiliation, never promises escalation, and never asserts anything
    about the issue that is not already in the record.
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass

from pydantic import BaseModel, Field


class FollowUp(BaseModel):
    """What a follow-up generator returns."""

    subject: str = Field(description="Subject line for the follow-up.")
    body: str = Field(description="The follow-up message itself.")
    provider: str = "unknown"


@dataclass
class FollowUpContext:
    """Everything a generator may use. Facts only — all of it is already on the record."""

    reference: str
    title: str
    category_label: str
    description: str
    location: str
    authority: str
    submission_channel: str | None
    reported_on: str
    days_overdue: int
    sla_days: int
    affected_count: int
    status_label: str


SYSTEM_PROMPT = """You draft civic follow-up messages for AskMyCity, an independent \
Indian civic-technology platform.

A citizen reported a problem. The authority's own published response window has passed \
without a recorded response. Write the follow-up the citizen will send themselves.

Rules:
- Firm and factual. Not angry, not pleading, not sarcastic.
- Use only the facts given. Invent nothing — no dates, no officer names, no rule or \
act numbers, no case references beyond the reference given.
- Never claim to represent a government body, and never say the citizen will escalate \
to courts, media or officials unless that is simply stated as their own option.
- Do not promise or predict what the authority will do.
- Reference the original report, how long ago it was filed, and the published window \
that has passed.
- British English. Under 200 words. No greeting placeholders like [Name].
- The subject line must include the reference."""


class FollowUpProvider(ABC):
    name: str = "unknown"

    @abstractmethod
    async def generate(self, ctx: FollowUpContext) -> FollowUp:
        """Draft a follow-up for an issue whose response window has passed."""


class TemplateFollowUpProvider(FollowUpProvider):
    """Deterministic fallback — the default, and what runs with no API key.

    Unlike the mock vision provider, this one is genuinely fit to send: a follow-up is
    a letter, not a classification, and a template writes a perfectly good letter.
    """

    name = "template"

    async def generate(self, ctx: FollowUpContext) -> FollowUp:
        lines = [
            f"This is a follow-up on civic issue {ctx.reference}, first reported on "
            f"{ctx.reported_on} and still recorded as \"{ctx.status_label}\".",
            "",
            f"Issue: {ctx.title} — {ctx.category_label}.",
            f"Location: {ctx.location}.",
            "",
            ctx.description,
            "",
            f"The published response window for this category is {ctx.sla_days} day"
            f"{'s' if ctx.sla_days != 1 else ''}. That window passed approximately "
            f"{ctx.days_overdue} day{'s' if ctx.days_overdue != 1 else ''} ago and no "
            "response has been recorded against the report.",
        ]
        if ctx.affected_count > 1:
            lines += [
                "",
                f"{ctx.affected_count} citizens have confirmed they are affected by this "
                "issue.",
            ]
        lines += [
            "",
            "I would be grateful for an update on the current status and the expected "
            "timeline for resolution.",
            "",
            "---",
            f"Reference: {ctx.reference}",
            "Sent by a citizen using AskMyCity, an independent civic-technology platform "
            "with no government affiliation. AskMyCity does not submit on any citizen's "
            "behalf and does not guarantee a response.",
        ]
        return FollowUp(
            subject=f"Follow-up: {ctx.title} (ref {ctx.reference})",
            body="\n".join(lines),
            provider=self.name,
        )


# Same rationale as the vision provider: a refusal here would leave a citizen with an
# overdue issue and no draft. Let the server re-route rather than dead-end.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

FOLLOWUP_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "body": {"type": "string"},
    },
    "required": ["subject", "body"],
    "additionalProperties": False,
}


class AnthropicFollowUpProvider(FollowUpProvider):
    """Claude-drafted follow-up, same structured-output contract as the vision side."""

    name = "anthropic"

    def __init__(self, api_key: str, model: str = "claude-opus-5") -> None:
        import anthropic

        # Mirrors anthropic_provider: an empty api_key would shadow an `ant auth login`
        # profile, so only pass it when we actually have one.
        self._client = (
            anthropic.AsyncAnthropic(api_key=api_key) if api_key else anthropic.AsyncAnthropic()
        )
        self._model = model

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

        response = await self._client.beta.messages.create(
            model=self._model,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Draft the follow-up using only these facts:\n"
                        + json.dumps(facts, indent=2)
                    ),
                }
            ],
            output_config={
                "effort": "low",
                "format": {"type": "json_schema", "schema": FOLLOWUP_SCHEMA},
            },
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )

        if response.stop_reason == "refusal":
            raise RuntimeError("Model declined to draft this follow-up.")

        text = next(b.text for b in response.content if b.type == "text")
        return FollowUp(**json.loads(text), provider=self.name)
