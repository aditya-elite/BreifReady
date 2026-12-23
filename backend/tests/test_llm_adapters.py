"""LLM adapters (OpenAI-compatible, Anthropic, Gemini) against httpx mock transports."""
from __future__ import annotations

import json

import httpx
import pytest

from app.config import Settings
from app.llm.anthropic_client import AnthropicClient
from app.llm.base import (
    LLMMalformedOutputError,
    LLMTimeoutError,
    LLMUnavailableError,
    gemini_schema,
    parse_json_strict,
    plain_schema,
    strict_schema,
)
from app.llm.factory import LLMConfigError, create_llm_client
from app.llm.gemini_client import GeminiClient
from app.llm.openai_client import OpenAIClient
from app.schemas.llm_output import LLMOutput
from app.services.pipeline import llm_json_schema

SCHEMA = LLMOutput.model_json_schema()
PAYLOAD = {"project_type": "website", "requirements": [], "notice": "x"}


def transport(handler):
    return httpx.MockTransport(handler)


def capture(reply_json, status=200, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=reply_json)

    return transport(handler)


def walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


# ---------------------------------------------------------------- JSON parsing


def test_parse_json_strict_accepts_object_and_single_fence():
    assert parse_json_strict('{"a": 1}') == {"a": 1}
    assert parse_json_strict('```json\n{"a": 1}\n```') == {"a": 1}


@pytest.mark.parametrize("bad", [None, "", "  ", "Sure! {\"a\":1}", "[1,2]", "{\"a\":1} trailing", "{bad json}", "\"str\""])
def test_parse_json_strict_rejects_everything_else(bad):
    with pytest.raises(LLMMalformedOutputError):
        parse_json_strict(bad)


# ---------------------------------------------------------------- schema adaptation


def test_strict_schema_is_self_contained_closed_and_keeps_property_names():
    s = strict_schema(SCHEMA)
    text = json.dumps(s)
    assert "$ref" not in text and "$defs" not in text
    for node in walk(s):
        if node.get("type") == "object" and "properties" in node:
            assert node["additionalProperties"] is False
            assert node["required"] == list(node["properties"])
    # a *property* called "title" must survive the stripping of the "title" keyword
    req_props = s["properties"]["requirements"]["items"]["properties"]
    assert "title" in req_props and req_props["title"]["type"] == "string"
    assert "maxLength" not in text and "minItems" not in text


def test_plain_and_gemini_schemas_have_no_refs():
    assert "$ref" not in json.dumps(plain_schema(SCHEMA))
    g = gemini_schema(SCHEMA)
    text = json.dumps(g)
    assert "$ref" not in text and "anyOf" not in text and "additionalProperties" not in text
    assert g["type"] == "OBJECT"
    req_props = g["properties"]["requirements"]["items"]["properties"]
    assert req_props["vague_term"]["nullable"] is True and req_props["vague_term"]["type"] == "STRING"
    assert "title" in req_props


# ---------------------------------------------------------------- OpenAI-compatible


async def test_openai_native_json_schema_request_and_parse():
    seen: list[httpx.Request] = []
    reply = {"choices": [{"message": {"content": json.dumps(PAYLOAD)}, "finish_reason": "stop"}]}
    c = OpenAIClient(api_key="sk-test", model="m1", temperature=0.0, transport=capture(reply, seen=seen))
    out = await c.analyze("SYS", "USER", SCHEMA, 5)
    assert out == PAYLOAD
    req = seen[0]
    assert str(req.url) == "https://api.openai.com/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer sk-test"
    body = json.loads(req.content)
    assert body["temperature"] == 0.0 and body["model"] == "m1"
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


async def test_openai_compatible_base_url_and_json_object_mode():
    seen: list[httpx.Request] = []
    reply = {"choices": [{"message": {"content": "```json\n" + json.dumps(PAYLOAD) + "\n```"}, "finish_reason": "stop"}]}
    c = OpenAIClient(
        api_key="k", model="glm-x", base_url="https://api.example.ai/api/v1/", temperature=None,
        structured_output="json_object", transport=capture(reply, seen=seen),
    )
    assert await c.analyze("SYS", "USER", SCHEMA, 5) == PAYLOAD
    assert str(seen[0].url) == "https://api.example.ai/api/v1/chat/completions"
    body = json.loads(seen[0].content)
    assert body["response_format"] == {"type": "json_object"}
    assert "temperature" not in body  # omitted when disabled
    assert "JSON Schema" in body["messages"][0]["content"]


async def test_openai_plain_mode_sends_no_response_format():
    seen: list[httpx.Request] = []
    reply = {"choices": [{"message": {"content": json.dumps(PAYLOAD)}}]}
    c = OpenAIClient(api_key="k", model="m", structured_output="none", transport=capture(reply, seen=seen))
    await c.analyze("S", "U", SCHEMA, 5)
    assert "response_format" not in json.loads(seen[0].content)


def test_openai_rejects_unknown_structured_mode():
    with pytest.raises(ValueError):
        OpenAIClient(api_key="k", model="m", structured_output="magic")


@pytest.mark.parametrize(
    "reply",
    [
        {"choices": []},
        {"choices": [{"message": {"content": None, "refusal": "no"}}]},
        {"choices": [{"message": {"content": "{\"a\":"}, "finish_reason": "length"}]},
        {"choices": [{"message": {"content": "not json"}}]},
        {"unexpected": True},
    ],
)
async def test_openai_malformed_replies_raise_malformed(reply):
    c = OpenAIClient(api_key="k", model="m", transport=capture(reply))
    with pytest.raises(LLMMalformedOutputError):
        await c.analyze("S", "U", SCHEMA, 5)


# ---------------------------------------------------------------- error mapping (shared helper)


async def test_http_errors_map_to_unavailable_without_leaking_body_or_key():
    secret_body = {"error": "client text: SECRET-CLIENT-TEXT key sk-leak"}
    c = OpenAIClient(api_key="sk-leak", model="m", transport=capture(secret_body, status=401))
    with pytest.raises(LLMUnavailableError) as exc:
        await c.analyze("S", "SECRET-CLIENT-TEXT", SCHEMA, 5)
    assert "SECRET" not in str(exc.value) and "sk-leak" not in str(exc.value)
    assert "401" in str(exc.value)


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_provider_error_statuses_map_to_unavailable(status):
    c = OpenAIClient(api_key="k", model="m", transport=capture({}, status=status))
    with pytest.raises(LLMUnavailableError):
        await c.analyze("S", "U", SCHEMA, 5)


async def test_timeout_maps_to_timeout_error():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    c = OpenAIClient(api_key="k", model="m", transport=transport(handler))
    with pytest.raises(LLMTimeoutError):
        await c.analyze("S", "U", SCHEMA, 5)


async def test_connection_failure_maps_to_unavailable():
    def handler(request):
        raise httpx.ConnectError("down", request=request)

    c = OpenAIClient(api_key="k", model="m", transport=transport(handler))
    with pytest.raises(LLMUnavailableError):
        await c.analyze("S", "U", SCHEMA, 5)


async def test_non_json_provider_body_maps_to_unavailable():
    c = OpenAIClient(api_key="k", model="m", transport=transport(lambda r: httpx.Response(200, text="<html>")))
    with pytest.raises(LLMUnavailableError):
        await c.analyze("S", "U", SCHEMA, 5)


# ---------------------------------------------------------------- Anthropic


async def test_anthropic_forced_tool_call():
    seen: list[httpx.Request] = []
    reply = {"stop_reason": "tool_use", "content": [{"type": "tool_use", "name": "submit_analysis", "input": PAYLOAD}]}
    c = AnthropicClient(api_key="ak", model="claude-x", temperature=0.0, transport=capture(reply, seen=seen))
    assert await c.analyze("SYS", "USER", SCHEMA, 5) == PAYLOAD
    req = seen[0]
    assert str(req.url) == "https://api.anthropic.com/v1/messages"
    assert req.headers["x-api-key"] == "ak" and req.headers["anthropic-version"]
    body = json.loads(req.content)
    assert body["tool_choice"] == {"type": "tool", "name": "submit_analysis"}
    assert body["system"] == "SYS" and body["temperature"] == 0.0
    assert "$ref" not in json.dumps(body["tools"][0]["input_schema"])


async def test_anthropic_text_fallback_and_failures():
    text_reply = {"content": [{"type": "text", "text": json.dumps(PAYLOAD)}]}
    assert await AnthropicClient(api_key="k", model="m", transport=capture(text_reply)).analyze("S", "U", SCHEMA, 5) == PAYLOAD
    for bad in ({"content": []}, {"stop_reason": "max_tokens", "content": []}, {"content": "x"}):
        with pytest.raises(LLMMalformedOutputError):
            await AnthropicClient(api_key="k", model="m", transport=capture(bad)).analyze("S", "U", SCHEMA, 5)


# ---------------------------------------------------------------- Gemini


async def test_gemini_request_shape_key_in_header_not_url():
    seen: list[httpx.Request] = []
    reply = {"candidates": [{"content": {"parts": [{"text": json.dumps(PAYLOAD)}]}, "finishReason": "STOP"}]}
    c = GeminiClient(api_key="gk-secret", model="models/gemini-x", temperature=0.1, transport=capture(reply, seen=seen))
    assert await c.analyze("SYS", "USER", SCHEMA, 5) == PAYLOAD
    req = seen[0]
    assert req.url.path == "/v1beta/models/gemini-x:generateContent"
    assert "gk-secret" not in str(req.url) and req.headers["x-goog-api-key"] == "gk-secret"
    body = json.loads(req.content)
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert body["generationConfig"]["temperature"] == 0.1
    assert body["systemInstruction"]["parts"][0]["text"] == "SYS"


@pytest.mark.parametrize(
    "reply",
    [
        {"candidates": []},
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "{"}]}}]},
        {"candidates": [{"content": {"parts": [{"text": "nope"}]}}]},
    ],
)
async def test_gemini_malformed_replies(reply):
    with pytest.raises(LLMMalformedOutputError):
        await GeminiClient(api_key="k", model="m", transport=capture(reply)).analyze("S", "U", SCHEMA, 5)


# ---------------------------------------------------------------- factory


def test_factory_selects_provider_and_validates_config():
    base = dict(llm_api_key="k", llm_model="m")
    assert isinstance(create_llm_client(Settings(llm_provider="openai", **base)), OpenAIClient)
    assert isinstance(create_llm_client(Settings(llm_provider="anthropic", **base)), AnthropicClient)
    assert isinstance(create_llm_client(Settings(llm_provider="gemini", **base)), GeminiClient)
    with pytest.raises(LLMConfigError):
        create_llm_client(Settings(llm_provider="other", **base))
    with pytest.raises(LLMConfigError):
        create_llm_client(Settings(llm_provider="openai", llm_model="m"))  # no key
    with pytest.raises(LLMConfigError):
        create_llm_client(Settings(llm_provider="openai", llm_api_key="k"))  # no model
    with pytest.raises(LLMConfigError):
        create_llm_client(Settings(llm_provider="openai", llm_structured_output="x", **base))


def test_pipeline_schema_helper_matches_model():
    assert llm_json_schema() == LLMOutput.model_json_schema()
