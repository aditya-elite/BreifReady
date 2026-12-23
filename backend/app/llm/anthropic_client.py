"""Anthropic adapter. Structured output via a single forced tool call: the tool's
`input_schema` is the response schema and `tool_choice` forces the model to call it, so the
arguments arrive as an already-parsed JSON object."""
from __future__ import annotations

import httpx

from app.llm.base import (
    LLMClient,
    LLMMalformedOutputError,
    parse_json_strict,
    plain_schema,
    post_json,
)

DEFAULT_BASE_URL = "https://api.anthropic.com"
API_VERSION = "2023-06-01"
TOOL_NAME = "submit_analysis"


class AnthropicClient(LLMClient):
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "",
        temperature: float | None = 0.0,
        max_output_tokens: int = 4096,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self._temperature = temperature
        self._max_tokens = max_output_tokens
        self._transport = transport

    async def analyze(self, system_prompt: str, user_prompt: str, json_schema: dict, timeout_s: float) -> dict:
        body: dict = {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
            "tools": [
                {
                    "name": TOOL_NAME,
                    "description": "Submit the structured analysis of the client request.",
                    "input_schema": plain_schema(json_schema),
                }
            ],
            "tool_choice": {"type": "tool", "name": TOOL_NAME},
        }
        if self._temperature is not None:
            body["temperature"] = self._temperature

        data = await post_json(
            f"{self._base_url}/v1/messages",
            headers={
                "x-api-key": self._api_key,
                "anthropic-version": API_VERSION,
                "content-type": "application/json",
            },
            body=body,
            timeout_s=timeout_s,
            transport=self._transport,
        )
        return self._extract(data)

    @staticmethod
    def _extract(data: dict) -> dict:
        if data.get("stop_reason") == "max_tokens":
            raise LLMMalformedOutputError("Model output was truncated")
        blocks = data.get("content")
        if not isinstance(blocks, list):
            raise LLMMalformedOutputError("Provider response had no content")
        for block in blocks:
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == TOOL_NAME:
                tool_input = block.get("input")
                if isinstance(tool_input, dict):
                    return tool_input
                raise LLMMalformedOutputError("Tool call arguments were not a JSON object")
        # Strict-JSON fallback: the model answered in text instead of calling the tool.
        text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
        return parse_json_strict(text)
