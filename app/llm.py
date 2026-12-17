"""One small client for any OpenAI-compatible chat endpoint.

Default: a local Ollama model (free, offline, private). The same code also works with
other OpenAI-compatible providers by setting SAATHI_LLM_BASE_URL / _API_KEY / _MODEL.
"""

from __future__ import annotations

import json
import os
from typing import AsyncIterator, Protocol

import httpx


class LLM(Protocol):
    def stream(self, messages: list[dict], max_tokens: int = 300) -> AsyncIterator[str]: ...
    async def complete(self, messages: list[dict], max_tokens: int = 300) -> str: ...


class OpenAICompatLLM:
    def __init__(self, base_url: str | None = None, model: str | None = None, api_key: str | None = None):
        self.base_url = (base_url or os.getenv("SAATHI_LLM_BASE_URL", "http://localhost:11434/v1")).rstrip("/")
        self.model = model or os.getenv("SAATHI_LLM_MODEL", "gemma4:12b")
        self.api_key = api_key if api_key is not None else os.getenv("SAATHI_LLM_API_KEY", "ollama")
        # Local CPU models can take minutes to load the first time.
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(600, connect=10))

    def _body(self, messages: list[dict], max_tokens: int, stream: bool) -> dict:
        body = {"model": self.model, "messages": messages, "temperature": 0.2,
                "max_tokens": max_tokens, "stream": stream}
        if "11434" in self.base_url:            # Ollama: skip the model's thinking phase, it only adds latency here
            body["reasoning_effort"] = "none"
        return body

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}"}

    async def stream(self, messages: list[dict], max_tokens: int = 300) -> AsyncIterator[str]:
        url = f"{self.base_url}/chat/completions"
        async with self._client.stream("POST", url, json=self._body(messages, max_tokens, True),
                                       headers=self._headers()) as r:
            r.raise_for_status()
            async for line in r.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                delta = json.loads(data)["choices"][0].get("delta", {}).get("content")
                if delta:
                    yield delta

    async def complete(self, messages: list[dict], max_tokens: int = 300) -> str:
        r = await self._client.post(f"{self.base_url}/chat/completions",
                                    json=self._body(messages, max_tokens, False), headers=self._headers())
        r.raise_for_status()
        return (r.json()["choices"][0]["message"].get("content") or "").strip()

    async def ping(self) -> bool:
        try:
            r = await self._client.get(f"{self.base_url}/models", headers=self._headers(), timeout=5)
            return r.status_code == 200
        except httpx.HTTPError:
            return False
