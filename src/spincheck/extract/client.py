"""Talking to a language model: one small interface, one OpenAI-compatible implementation.

Replies are cached on disk by request, so re-running an eval costs nothing and gives the
same answer.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx

from spincheck.config import Settings

# Far above any real reply (about 2,000). Stops a model that has started repeating itself.
MAX_REPLY_TOKENS = 4000
RETRYABLE = frozenset({408, 429, 500, 502, 503, 504})


class LLMError(Exception):
    pass


@dataclass
class Usage:
    requests: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class LLMClient(Protocol):
    model: str
    usage: Usage

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> str:
        """The model's reply, as JSON text meant to match `schema`."""
        ...


class ChatCompletionsClient:
    """Any OpenAI-compatible endpoint; OpenRouter by default (D-006)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        *,
        cache_dir: Path | None = None,
        max_attempts: int = 6,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        self.usage = Usage()
        self._lock = threading.Lock()  # passages are sent in parallel
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._openrouter = httpx.URL(base_url).host.endswith("openrouter.ai")
        self._cache = cache_dir
        self._max_attempts = max_attempts
        self._sleep = sleep
        self._http = httpx.Client(
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(120.0),
            transport=transport,
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> ChatCompletionsClient:
        if settings.llm_api_key is None or not settings.llm_api_key.get_secret_value():
            raise LLMError("LLM_API_KEY is not set; use --extractor rules, or add a key to .env")
        return cls(
            settings.llm_base_url,
            settings.llm_api_key.get_secret_value(),
            settings.llm_model,
            cache_dir=settings.spincheck_cache_dir / "llm",
        )

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> str:
        body: dict[str, Any] = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "claims", "strict": True, "schema": schema},
            },
        }
        if self._openrouter:
            # Only hosts that enforce the schema and don't keep prompts, fastest first.
            body["provider"] = {
                "require_parameters": True,
                "data_collection": "deny",
                "sort": "throughput",
            }
        key = hashlib.sha256(json.dumps([self._url, body], sort_keys=True).encode()).hexdigest()
        path = self._cache / f"{key}.json" if self._cache is not None else None
        if path is not None and path.exists():
            with self._lock:
                self.usage.cache_hits += 1
            return path.read_text(encoding="utf-8")
        content = self._post(body)
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        return content

    def _post(self, body: dict[str, Any]) -> str:
        problem = ""
        for attempt in range(self._max_attempts):
            if attempt:
                self._sleep(2.0 ** (attempt - 1))
            with self._lock:
                self.usage.requests += 1
            try:
                r = self._http.post(self._url, json={**body, "max_tokens": MAX_REPLY_TOKENS})
            except httpx.TransportError as exc:
                problem = type(exc).__name__
                continue
            if r.status_code in RETRYABLE:
                problem = f"HTTP {r.status_code}"
                continue
            if r.status_code != 200:
                raise LLMError(f"HTTP {r.status_code}: {r.text[:300]}")
            data = r.json()
            used = data.get("usage") or {}
            with self._lock:
                self.usage.input_tokens += used.get("prompt_tokens") or 0
                self.usage.output_tokens += used.get("completion_tokens") or 0
            try:
                choice = data["choices"][0]
                content = choice["message"]["content"]
            except (KeyError, IndexError, TypeError):
                problem = f"no reply in response: {str(data)[:200]}"
                continue
            if choice.get("finish_reason") == "length":
                raise LLMError("reply was cut off; send a shorter passage")
            if content:
                return str(content)
            problem = "empty reply"
        raise LLMError(f"gave up after {self._max_attempts} attempts: {problem}")
