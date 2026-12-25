"""A small client for any service that offers the OpenAI chat format. Off without a key."""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

log = logging.getLogger("laptopiq")

DEFAULT_MODEL = "openai/gpt-oss-120b"
FAILURES, PAUSE = 3, 60.0  # after 3 failures in a row, do not try again for a minute
LONGEST_PAUSE = 3600.0


@dataclass(frozen=True)
class Settings:
    key: str = field(default="", repr=False)  # never printed or logged
    url: str = "https://api.groq.com/openai/v1"
    model: str = DEFAULT_MODEL
    seconds: float = 5.0
    reword: bool = False  # also let the model reword the answers

    @classmethod
    def from_env(cls) -> Settings:
        def value(name: str, default: str = "") -> str:
            return os.environ.get(name, "").strip() or default
        return cls(value("LLM_API_KEY"), value("LLM_BASE_URL", cls.url).rstrip("/"),
                   value("LLM_MODEL", cls.model),
                   reword=value("LLM_REWORD").lower() in ("1", "yes", "true", "on"))


class Service:
    """Asks the model. Every failure gives None, so the chatbot goes on without it."""

    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self.settings = settings
        self._client = client or (httpx.Client(timeout=settings.seconds) if settings.key else None)
        self._failures = 0
        self._paused_until = 0.0

    @property
    def on(self) -> bool:
        return bool(self.settings.key)

    def ask(self, system: str, user: dict[str, Any], *, temperature: float = 0.0,
            tokens: int = 500, as_json: bool = False) -> str | None:
        if not self.on or self._client is None or time.monotonic() < self._paused_until:
            return None
        body: dict[str, Any] = {
            "model": self.settings.model, "temperature": temperature, "max_tokens": tokens,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": json.dumps(user, ensure_ascii=False)}]}
        if as_json:
            body["response_format"] = {"type": "json_object"}
        if "gpt-oss" in self.settings.model:
            body["reasoning_effort"] = "low"  # these models think first, which takes time
        try:
            response = self._client.post(
                f"{self.settings.url}/chat/completions", json=body,
                headers={"Authorization": f"Bearer {self.settings.key}"})
            response.raise_for_status()
            text = str(response.json()["choices"][0]["message"]["content"]).strip()
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            status = getattr(getattr(error, "response", None), "status_code", "")
            log.warning("AI service failed: %s %s", type(error).__name__, status)
            if status == 429:  # too many requests: wait as long as the service says
                self._paused_until = time.monotonic() + self._wait(error)
            self._failures += 1
            if self._failures >= FAILURES:
                self._paused_until = max(self._paused_until, time.monotonic() + PAUSE)
                self._failures = 0
            return None
        self._failures = 0
        return text

    @staticmethod
    def _wait(error: Exception) -> float:
        response = getattr(error, "response", None)
        try:
            seconds = float(response.headers["retry-after"]) if response is not None else PAUSE
        except (KeyError, ValueError):
            seconds = PAUSE
        return min(max(seconds, 1.0), LONGEST_PAUSE)
