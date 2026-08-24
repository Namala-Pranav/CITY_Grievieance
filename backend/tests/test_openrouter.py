"""OpenRouter provider.

Every test here runs against a mocked transport — no key, no network, no spend. What is
being protected is the fragile part: a stealth endpoint that ignores `response_format`,
returns a fence, runs out of tokens mid-reasoning, or vanishes entirely must not turn a
citizen's report into an unhandled 500.
"""
from __future__ import annotations

import base64
import json

import httpx
import pytest

from app.ai.base import ANALYSIS_SCHEMA, CATEGORIES
from app.ai.followup import FollowUpContext
from app.ai.openrouter_provider import (
    DEFAULT_MODEL,
    OpenRouterFollowUpProvider,
    OpenRouterVisionProvider,
    _extract_json,
    _repair,
)

VALID = {
    "category": "pothole",
    "title": "Large pothole on the main road",
    "description": "A large pothole spanning the left lane.",
    "severity": "high",
    "confidence": 0.91,
    "safety_risk": True,
    "is_civic_issue": True,
}


class TestExtractJson:
    def test_plain_json(self):
        assert _extract_json('{"a": 1}') == {"a": 1}

    def test_tolerates_a_markdown_fence(self):
        """Strict schema mode should prevent this; stealth endpoints do not always honour it."""
        assert _extract_json('```json\n{"a": 1}\n```') == {"a": 1}
        assert _extract_json('```\n{"a": 1}\n```') == {"a": 1}

    def test_tolerates_surrounding_prose(self):
        assert _extract_json('Here you go:\n{"a": 1}\nHope that helps.') == {"a": 1}

    def test_handles_nested_objects_in_prose(self):
        text = 'Result: {"a": {"b": 2}} done'
        assert _extract_json(text) == {"a": {"b": 2}}

    def test_raises_something_actionable_on_pure_prose(self):
        with pytest.raises(ValueError, match="did not return JSON"):
            _extract_json("I am unable to analyse this image.")


class TestRepair:
    """Regression cover for a real observation, not a hypothetical.

    Sent `strict: true` with all seven fields in `required`, ox-alpha returned an object
    with `title` missing, and Pydantic then rejected the whole analysis -- a citizen got a
    502 because a label was absent.
    """

    def test_a_missing_title_is_derived_from_the_category(self):
        out = _repair({**VALID, "title": None})
        assert out["title"] == "Pothole on a public road"
        del out["title"]

    def test_a_title_absent_entirely_is_also_filled(self):
        payload = {k: v for k, v in VALID.items() if k != "title"}
        assert _repair(payload)["title"]

    def test_a_real_title_is_left_alone(self):
        assert _repair(dict(VALID))["title"] == VALID["title"]

    def test_off_list_category_becomes_other(self):
        assert _repair({**VALID, "category": "meteor_strike"})["category"] == "other"

    def test_every_category_has_a_derivable_title(self):
        for category in CATEGORIES:
            payload = {k: v for k, v in VALID.items() if k != "title"}
            payload["category"] = category
            assert _repair(payload)["title"], f"no fallback title for {category}"

    def test_missing_severity_defaults_to_medium(self):
        payload = {k: v for k, v in VALID.items() if k != "severity"}
        assert _repair(payload)["severity"] == "medium"

    def test_confidence_is_never_invented(self):
        """It is shown to the citizen and asked to be trusted. A guessed number would be
        a fabricated metric, so a missing confidence must fail loudly instead."""
        payload = {k: v for k, v in VALID.items() if k != "confidence"}
        assert "confidence" not in _repair(payload)

    def test_is_civic_issue_is_never_invented(self):
        """Guessing it would decide on the citizen's behalf whether their report counts."""
        payload = {k: v for k, v in VALID.items() if k != "is_civic_issue"}
        assert "is_civic_issue" not in _repair(payload)

    def test_description_is_never_invented(self):
        payload = {k: v for k, v in VALID.items() if k != "description"}
        assert "description" not in _repair(payload)


def _provider(handler, cls=OpenRouterVisionProvider):
    """Build a provider whose HTTP calls are served by `handler`."""
    provider = cls(api_key="test-key")
    transport = httpx.MockTransport(handler)
    original = httpx.AsyncClient

    def patched(*args, **kwargs):
        kwargs["transport"] = transport
        return original(*args, **kwargs)

    return provider, patched


def _ok(payload: dict, finish: str = "stop") -> httpx.Response:
    return httpx.Response(
        200, json={"choices": [{"finish_reason": finish, "message": {"content": json.dumps(payload)}}]}
    )


@pytest.mark.asyncio
class TestVisionProvider:
    async def test_requires_a_key(self):
        with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
            OpenRouterVisionProvider(api_key="")

    async def test_happy_path(self, monkeypatch):
        provider, patched = _provider(lambda request: _ok(VALID))
        monkeypatch.setattr(httpx, "AsyncClient", patched)

        result = await provider.analyze(b"\xff\xd8\xff", "image/jpeg")
        assert result.category == "pothole"
        assert result.confidence == 0.91
        assert result.provider == "openrouter", "the adapter stamps this, not the model"

    async def test_sends_the_image_as_a_data_url(self, monkeypatch):
        seen = {}

        def handler(request):
            seen.update(json.loads(request.content))
            return _ok(VALID)

        provider, patched = _provider(handler)
        monkeypatch.setattr(httpx, "AsyncClient", patched)
        await provider.analyze(b"\xff\xd8\xff", "image/png")

        content = seen["messages"][1]["content"]
        image = next(part for part in content if part["type"] == "image_url")
        encoded = base64.standard_b64encode(b"\xff\xd8\xff").decode()
        assert image["image_url"]["url"] == f"data:image/png;base64,{encoded}"

    async def test_pins_reasoning_effort_low(self, monkeypatch):
        """ox-alpha has mandatory reasoning defaulting to `max`, which blows the
        few-seconds budget the two-call report flow is designed around."""
        seen = {}

        def handler(request):
            seen.update(json.loads(request.content))
            return _ok(VALID)

        provider, patched = _provider(handler)
        monkeypatch.setattr(httpx, "AsyncClient", patched)
        await provider.analyze(b"x", "image/jpeg")

        assert seen["reasoning"] == {"effort": "low"}
        assert seen["model"] == DEFAULT_MODEL

    async def test_requests_the_shared_schema(self, monkeypatch):
        seen = {}

        def handler(request):
            seen.update(json.loads(request.content))
            return _ok(VALID)

        provider, patched = _provider(handler)
        monkeypatch.setattr(httpx, "AsyncClient", patched)
        await provider.analyze(b"x", "image/jpeg")

        fmt = seen["response_format"]
        assert fmt["type"] == "json_schema"
        assert fmt["json_schema"]["strict"] is True
        assert fmt["json_schema"]["schema"] == ANALYSIS_SCHEMA

    async def test_a_response_missing_title_still_succeeds(self, monkeypatch):
        """End-to-end version of the observed failure: this used to 502."""
        payload = {k: v for k, v in VALID.items() if k != "title"}
        provider, patched = _provider(lambda request: _ok(payload))
        monkeypatch.setattr(httpx, "AsyncClient", patched)

        result = await provider.analyze(b"x", "image/jpeg")
        assert result.title == "Pothole on a public road"
        assert result.confidence == VALID["confidence"], "real values must survive repair"

    async def test_a_response_missing_confidence_still_fails(self, monkeypatch):
        payload = {k: v for k, v in VALID.items() if k != "confidence"}
        provider, patched = _provider(lambda request: _ok(payload))
        monkeypatch.setattr(httpx, "AsyncClient", patched)

        with pytest.raises(Exception):
            await provider.analyze(b"x", "image/jpeg")

    async def test_off_list_category_falls_back_to_other(self, monkeypatch):
        """A non-strict endpoint can return a category outside CATEGORIES. Routing sends
        'other' to the city's general grievance cell, which is the safe landing spot."""
        payload = {**VALID, "category": "meteor_strike"}
        provider, patched = _provider(lambda request: _ok(payload))
        monkeypatch.setattr(httpx, "AsyncClient", patched)

        result = await provider.analyze(b"x", "image/jpeg")
        assert result.category == "other"
        assert result.category in CATEGORIES

    async def test_fenced_response_still_parses(self, monkeypatch):
        body = {"choices": [{"finish_reason": "stop",
                             "message": {"content": "```json\n" + json.dumps(VALID) + "\n```"}}]}
        provider, patched = _provider(lambda request: httpx.Response(200, json=body))
        monkeypatch.setattr(httpx, "AsyncClient", patched)
        assert (await provider.analyze(b"x", "image/jpeg")).category == "pothole"

    async def test_withdrawn_model_gives_a_recognisable_error(self, monkeypatch):
        """Stealth listings disappear. The message must make that obvious."""
        provider, patched = _provider(
            lambda request: httpx.Response(404, json={"error": {"message": "model not found"}})
        )
        monkeypatch.setattr(httpx, "AsyncClient", patched)

        with pytest.raises(RuntimeError, match="404"):
            await provider.analyze(b"x", "image/jpeg")

    async def test_error_body_on_a_200_is_still_an_error(self, monkeypatch):
        provider, patched = _provider(
            lambda request: httpx.Response(200, json={"error": {"message": "rate limited"}})
        )
        monkeypatch.setattr(httpx, "AsyncClient", patched)

        with pytest.raises(RuntimeError, match="rate limited"):
            await provider.analyze(b"x", "image/jpeg")

    async def test_content_filter_is_reported_plainly(self, monkeypatch):
        body = {"choices": [{"finish_reason": "content_filter", "message": {"content": ""}}]}
        provider, patched = _provider(lambda request: httpx.Response(200, json=body))
        monkeypatch.setattr(httpx, "AsyncClient", patched)

        with pytest.raises(RuntimeError, match="declined"):
            await provider.analyze(b"x", "image/jpeg")

    async def test_empty_reply_explains_the_reasoning_budget(self, monkeypatch):
        """The most likely real failure on a mandatory-reasoning model."""
        body = {"choices": [{"finish_reason": "length", "message": {"content": ""}}]}
        provider, patched = _provider(lambda request: httpx.Response(200, json=body))
        monkeypatch.setattr(httpx, "AsyncClient", patched)

        with pytest.raises(RuntimeError, match="reasoning"):
            await provider.analyze(b"x", "image/jpeg")


@pytest.mark.asyncio
class TestFollowUpProvider:
    async def test_drafts_a_follow_up(self, monkeypatch):
        drafted = {"subject": "Follow-up: pothole (ref abc)", "body": "Body text."}
        provider, patched = _provider(lambda request: _ok(drafted), cls=OpenRouterFollowUpProvider)
        monkeypatch.setattr(httpx, "AsyncClient", patched)

        result = await provider.generate(
            FollowUpContext(
                reference="abc", title="Pothole", category_label="pothole on a public road",
                description="D", location="KPHB", authority="GHMC Roads",
                submission_channel="My GHMC app", reported_on="2026-08-01",
                days_overdue=3, sla_days=7, affected_count=12, status_label="reported",
            )
        )
        assert result.subject.startswith("Follow-up")
        assert result.provider == "openrouter"

    async def test_sends_only_facts_already_on_the_record(self, monkeypatch):
        seen = {}

        def handler(request):
            seen.update(json.loads(request.content))
            return _ok({"subject": "s", "body": "b"})

        provider, patched = _provider(handler, cls=OpenRouterFollowUpProvider)
        monkeypatch.setattr(httpx, "AsyncClient", patched)
        await provider.generate(
            FollowUpContext(
                reference="abc", title="Pothole", category_label="pothole on a public road",
                description="D", location="KPHB", authority="GHMC Roads",
                submission_channel=None, reported_on="2026-08-01",
                days_overdue=3, sla_days=7, affected_count=12, status_label="reported",
            )
        )
        sent = seen["messages"][1]["content"]
        assert "abc" in sent and "GHMC Roads" in sent
        assert "invent" not in sent.lower(), "the rule belongs in the system prompt, not the facts"
