"""Provider-independent LLM interface, error taxonomy and shared helpers.

Adapters hide provider specifics behind ONE method. Error messages raised here deliberately
carry no response bodies, URLs or request content: they may end up in logs.
"""
from __future__ import annotations

import copy
import json
import re
from abc import ABC, abstractmethod
from typing import Any

import httpx


class LLMError(Exception):
    """Base class for all provider-layer failures."""


class LLMTimeoutError(LLMError):
    """The provider did not answer within the per-call timeout."""


class LLMUnavailableError(LLMError):
    """Network failure, auth/quota problem, provider 4xx/5xx, or a misconfigured provider."""


class LLMMalformedOutputError(LLMError):
    """The provider answered, but not with a usable JSON object. Eligible for the one retry."""


class LLMClient(ABC):
    """One core method; everything else is adapter detail."""

    @abstractmethod
    async def analyze(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict,
        timeout_s: float,
    ) -> dict:
        """Return the model's structured answer as a parsed JSON object (dict)."""


# --------------------------------------------------------------------------------------
# Strict JSON parsing (fallback when native structured output is unavailable)
# --------------------------------------------------------------------------------------

_FENCE_RE = re.compile(r"^\s*```(?:json|JSON)?\s*\n(.*?)\n\s*```\s*$", re.DOTALL)


def parse_json_strict(text: str | None) -> dict:
    """Parse a model reply that must be exactly one JSON object.

    A single surrounding markdown code fence is tolerated (a common provider habit); any
    other prose, trailing text, or a non-object top level is rejected.
    """
    if not text or not text.strip():
        raise LLMMalformedOutputError("Model returned an empty reply")
    candidate = text.strip()
    fence = _FENCE_RE.match(candidate)
    if fence:
        candidate = fence.group(1).strip()
    try:
        value = json.loads(candidate)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise LLMMalformedOutputError("Model reply was not valid JSON") from exc
    if not isinstance(value, dict):
        raise LLMMalformedOutputError("Model reply was not a JSON object")
    return value


# --------------------------------------------------------------------------------------
# JSON-schema adaptation. Pydantic emits $defs/$ref, titles, defaults and validation
# keywords that several providers reject. Pydantic re-validates everything afterwards, so the
# schema sent to a provider only needs to describe the SHAPE.
# --------------------------------------------------------------------------------------

_STRIP_KEYS = frozenset(
    {
        "title", "default", "examples", "minLength", "maxLength", "minItems", "maxItems",
        "pattern", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "format",
    }
)


def inline_refs(schema: dict) -> dict:
    """Return a copy of `schema` with every local $ref replaced by its definition."""
    root = copy.deepcopy(schema)
    defs = root.pop("$defs", {})

    def resolve(node: Any, depth: int = 0) -> Any:
        if depth > 32:
            raise ValueError("schema nesting too deep (recursive $ref?)")
        if isinstance(node, dict):
            if "$ref" in node:
                name = node["$ref"].rsplit("/", 1)[-1]
                extra = {k: v for k, v in node.items() if k != "$ref"}
                return resolve({**copy.deepcopy(defs[name]), **extra}, depth + 1)
            return {k: resolve(v, depth + 1) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve(v, depth + 1) for v in node]
        return node

    return resolve(root)


def _clean(node: Any) -> Any:
    """Drop validation-only keywords. Property NAMES (e.g. a field called "title") are kept:
    only schema keywords are stripped, never the keys of a `properties` mapping."""
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key == "properties" and isinstance(value, dict):
                out[key] = {name: _clean(sub) for name, sub in value.items()}
            elif key in _STRIP_KEYS:
                continue
            else:
                out[key] = _clean(value)
        return out
    if isinstance(node, list):
        return [_clean(v) for v in node]
    return node


def _strictify(node: Any) -> Any:
    """OpenAI strict mode: objects forbid extra keys and list every property as required."""
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key == "properties" and isinstance(value, dict):
                out[key] = {name: _strictify(sub) for name, sub in value.items()}
            else:
                out[key] = _strictify(value)
        if out.get("type") == "object" and "properties" in out:
            out["additionalProperties"] = False
            out["required"] = list(out["properties"].keys())
        return out
    if isinstance(node, list):
        return [_strictify(v) for v in node]
    return node


def strict_schema(json_schema: dict) -> dict:
    """Schema suited to OpenAI-style strict structured outputs."""
    return _strictify(_clean(inline_refs(json_schema)))


def plain_schema(json_schema: dict) -> dict:
    """Self-contained schema without $ref (used for Anthropic tool input_schema)."""
    return _clean(inline_refs(json_schema))


def _to_gemini(node: Any) -> Any:
    if isinstance(node, list):
        return [_to_gemini(v) for v in node]
    if not isinstance(node, dict):
        return node
    node = dict(node)
    any_of = node.get("anyOf")
    if any_of:
        non_null = [s for s in any_of if s.get("type") != "null"]
        nullable = len(non_null) != len(any_of)
        if len(non_null) == 1:
            merged = {**_to_gemini(non_null[0]), **{k: v for k, v in node.items() if k != "anyOf"}}
            if nullable:
                merged["nullable"] = True
            return merged
        node["anyOf"] = [_to_gemini(s) for s in non_null]
        if nullable:
            node["nullable"] = True
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in ("additionalProperties", "$schema"):
            continue
        if key == "type" and isinstance(value, str):
            out[key] = value.upper()
        elif key == "properties":
            out[key] = {name: _to_gemini(sub) for name, sub in value.items()}
        else:
            out[key] = _to_gemini(value)
    return out


def gemini_schema(json_schema: dict) -> dict:
    """OpenAPI-subset schema accepted by Gemini's `responseSchema`."""
    cleaned = _clean(inline_refs(json_schema))
    converted = _to_gemini(cleaned)
    _require_all(converted)
    return converted


def _require_all(node: Any) -> None:
    if isinstance(node, dict):
        if node.get("type") == "OBJECT" and "properties" in node:
            node["required"] = list(node["properties"].keys())
        for v in node.values():
            _require_all(v)
    elif isinstance(node, list):
        for v in node:
            _require_all(v)


def schema_as_prompt_text(json_schema: dict) -> str:
    """Schema rendered for prompt-only JSON modes (no native schema support)."""
    return json.dumps(plain_schema(json_schema), indent=2, sort_keys=False)


# --------------------------------------------------------------------------------------
# HTTP helper with a uniform error mapping
# --------------------------------------------------------------------------------------


async def post_json(
    url: str,
    *,
    headers: dict[str, str],
    body: dict,
    timeout_s: float,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict:
    """POST JSON and return the parsed JSON envelope, mapping every failure to LLMError.

    Raised messages never include the URL, response body or request content.
    """
    timeout = httpx.Timeout(timeout_s, connect=min(timeout_s, 10.0))
    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport, follow_redirects=False) as client:
            response = await client.post(url, headers=headers, json=body)
    except httpx.TimeoutException as exc:
        raise LLMTimeoutError("Provider request timed out") from exc
    except httpx.HTTPError as exc:
        raise LLMUnavailableError("Could not reach the provider") from exc

    if response.status_code >= 400:
        raise LLMUnavailableError(f"Provider returned HTTP {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise LLMUnavailableError("Provider returned a non-JSON response") from exc
    if not isinstance(data, dict):
        raise LLMUnavailableError("Provider returned an unexpected response shape")
    return data
