"""Groq chat client with structured JSON output and quota handling."""

from __future__ import annotations

import json
import logging

from groq import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    Groq,
    InternalServerError,
    PermissionDeniedError,
    RateLimitError,
)

from app.config import Settings, get_settings
from app.llm.base import ANSWER_SCHEMA, LLMUnavailableError
from app.llm.quota import Quota, estimate_tokens, parse_retry_after

log = logging.getLogger(__name__)


class GroqClient:
    def __init__(self, settings: Settings | None = None, quota: Quota | None = None, client=None):
        self.settings = settings or get_settings()
        self.quota = quota or Quota.from_settings(self.settings)
        key = self.settings.llm_api_key.get_secret_value().strip()
        self._require_key = client is None
        self._client = client or Groq(
            api_key=key or "missing",
            timeout=self.settings.llm_timeout_seconds,
            max_retries=0,
        )

    def complete_json(self, system: str, user: str, schema: dict | None = None) -> dict:
        schema = schema or ANSWER_SCHEMA
        if self._require_key and not self.settings.llm_api_key.get_secret_value().strip():
            raise LLMUnavailableError("missing_api_key")
        prompt_tokens = estimate_tokens(system) + estimate_tokens(user)
        if not self.quota.can_reserve(prompt_tokens):
            raise LLMUnavailableError("quota")
        reserved = self.quota.reserve(prompt_tokens)
        try:
            raw = self._client.chat.completions.with_raw_response.create(
                model=self.settings.llm_model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": "answer", "strict": True, "schema": schema},
                },
                max_completion_tokens=self.settings.llm_max_completion_tokens,
                reasoning_effort=self.settings.llm_reasoning_effort,
                include_reasoning=False,
                temperature=self.settings.llm_temperature,
                stream=False,
            )
        except RateLimitError as exc:
            headers = _headers(getattr(exc, "response", None))
            self.quota.sync_headers(headers)
            self.quota.pause(parse_retry_after(headers.get("retry-after")))
            raise LLMUnavailableError("rate_limited") from exc
        except (AuthenticationError, PermissionDeniedError) as exc:
            log.error("Groq authentication failed: %s", type(exc).__name__)
            self.quota.disable()
            raise LLMUnavailableError("auth") from exc
        except APITimeoutError as exc:
            raise LLMUnavailableError("timeout") from exc
        except (InternalServerError, APIConnectionError) as exc:
            raise LLMUnavailableError("unavailable") from exc
        except BadRequestError as exc:
            raise LLMUnavailableError("bad_request") from exc
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in {401, 403}:
                self.quota.disable()
                raise LLMUnavailableError("auth") from exc
            if status == 429:
                headers = _headers(getattr(exc, "response", None))
                self.quota.sync_headers(headers)
                self.quota.pause(parse_retry_after(headers.get("retry-after")))
                raise LLMUnavailableError("rate_limited") from exc
            if status and status >= 500:
                raise LLMUnavailableError("unavailable") from exc
            raise LLMUnavailableError("unavailable") from exc

        headers = _headers(raw)
        self.quota.sync_headers(headers)
        completion = raw.parse()
        usage = getattr(completion, "usage", None)
        actual_prompt = getattr(usage, "prompt_tokens", prompt_tokens) or prompt_tokens
        actual_completion = getattr(usage, "completion_tokens", 0) or 0
        self.quota.reconcile(reserved, actual_prompt, actual_completion)

        choice = completion.choices[0]
        if getattr(choice, "finish_reason", None) == "length":
            raise LLMUnavailableError("truncated")
        content = getattr(choice.message, "content", None) or ""
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMUnavailableError("invalid_json") from exc
        if not isinstance(parsed, dict):
            raise LLMUnavailableError("invalid_json")
        return parsed


def _headers(source) -> dict[str, str]:
    headers = getattr(source, "headers", source) or {}
    try:
        items = headers.items()
    except AttributeError:
        return {}
    return {str(key).lower(): str(value) for key, value in items}
