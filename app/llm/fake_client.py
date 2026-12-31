"""Scripted LLM client for offline tests."""

from __future__ import annotations

import re

from app.llm.base import LLMUnavailableError

_CHUNK_RE = re.compile(r"^\[([^\]]+)\]\s*(.+)$", re.MULTILINE)


class FakeLLMClient:
    def __init__(self, script: list | None = None, error: Exception | None = None):
        self.script = list(script or [])
        self.error = error
        self.calls: list[dict] = []

    def complete_json(self, system: str, user: str, schema: dict) -> dict:
        self.calls.append({"system": system, "user": user, "schema": schema})
        if self.error is not None:
            raise self.error
        if self.script:
            item = self.script.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return self._default(user)

    def _default(self, user: str) -> dict:
        chunks = _CHUNK_RE.findall(user)
        if not chunks:
            return {"answerable": False, "answer": "", "used_chunk_ids": []}
        chunk_id, text = chunks[0]
        return {"answerable": True, "answer": text.strip(), "used_chunk_ids": [chunk_id]}


def unavailable(reason: str = "unavailable") -> LLMUnavailableError:
    return LLMUnavailableError(reason)
