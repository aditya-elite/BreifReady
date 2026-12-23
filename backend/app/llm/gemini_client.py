"""Google Gemini adapter (Generative Language API, `generateContent`).

Uses JSON mime type plus `responseSchema`. The API key travels in a header, never in the URL,
so it cannot leak through exception text or access logs."""
from __future__ import annotations

import httpx

from app.llm.base import (
    LLMClient,
    LLMMalformedOutputError,
    gemini_schema,
    parse_json_strict,
    post_json,
)

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com"


class GeminiClient(LLMClient):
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
        self._model = model.removeprefix("models/")
        self._base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self._temperature = temperature
        self._max_tokens = max_output_tokens
        self._transport = transport

    async def analyze(self, system_prompt: str, user_prompt: str, json_schema: dict, timeout_s: float) -> dict:
        generation_config: dict = {
            "responseMimeType": "application/json",
            "responseSchema": gemini_schema(json_schema),
            "maxOutputTokens": self._max_tokens,
        }
        if self._temperature is not None:
            generation_config["temperature"] = self._temperature

        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }
        data = await post_json(
            f"{self._base_url}/v1beta/models/{self._model}:generateContent",
            headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
            body=body,
            timeout_s=timeout_s,
            transport=self._transport,
        )
        return self._extract(data)

    @staticmethod
    def _extract(data: dict) -> dict:
        feedback = data.get("promptFeedback") or {}
        if feedback.get("blockReason"):
            raise LLMMalformedOutputError("Prompt was blocked by the provider")
        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise LLMMalformedOutputError("Provider response had no candidates")
        candidate = candidates[0]
        if candidate.get("finishReason") in ("MAX_TOKENS", "SAFETY", "RECITATION"):
            raise LLMMalformedOutputError("Model output was incomplete or blocked")
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        return parse_json_strict(text)
