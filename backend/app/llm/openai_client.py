"""OpenAI-compatible adapter (Chat Completions).

Works with OpenAI and with any provider that exposes the same Chat Completions surface via
LLM_BASE_URL. Providers differ in structured-output support, so the mode is explicit and
operator-chosen (LLM_STRUCTURED_OUTPUT) rather than guessed with hidden extra calls:

* ``json_schema`` - native strict schema (OpenAI and compatible servers)
* ``json_object`` - JSON mode, schema described in the prompt
* ``none``        - plain text, schema described in the prompt, strict JSON parsing
"""
from __future__ import annotations

import httpx

from app.llm.base import (
    LLMClient,
    LLMMalformedOutputError,
    parse_json_strict,
    post_json,
    schema_as_prompt_text,
    strict_schema,
)

DEFAULT_BASE_URL = "https://api.openai.com/v1"
_MODES = ("json_schema", "json_object", "none")


class OpenAIClient(LLMClient):
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "",
        temperature: float | None = 0.0,
        structured_output: str = "json_schema",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if structured_output not in _MODES:
            raise ValueError(f"LLM_STRUCTURED_OUTPUT must be one of {_MODES}")
        self._api_key = api_key
        self._model = model
        self._base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self._temperature = temperature
        self._mode = structured_output
        self._transport = transport

    async def analyze(self, system_prompt: str, user_prompt: str, json_schema: dict, timeout_s: float) -> dict:
        system = system_prompt
        body: dict = {"model": self._model}
        if self._temperature is not None:
            body["temperature"] = self._temperature

        if self._mode == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "briefready_analysis", "strict": True, "schema": strict_schema(json_schema)},
            }
        else:
            if self._mode == "json_object":
                body["response_format"] = {"type": "json_object"}
            system = (
                f"{system_prompt}\n\nReturn ONLY one JSON object (no prose, no code fences) "
                f"that conforms to this JSON Schema:\n{schema_as_prompt_text(json_schema)}"
            )

        body["messages"] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user_prompt},
        ]

        data = await post_json(
            f"{self._base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
            body=body,
            timeout_s=timeout_s,
            transport=self._transport,
        )
        return self._extract(data)

    @staticmethod
    def _extract(data: dict) -> dict:
        try:
            choice = data["choices"][0]
            message = choice["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMMalformedOutputError("Provider response had no message") from exc
        if message.get("refusal"):
            raise LLMMalformedOutputError("Model declined to answer")
        if choice.get("finish_reason") == "length":
            raise LLMMalformedOutputError("Model output was truncated")
        content = message.get("content")
        if isinstance(content, list):  # some compatible servers return content parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        return parse_json_strict(content)
