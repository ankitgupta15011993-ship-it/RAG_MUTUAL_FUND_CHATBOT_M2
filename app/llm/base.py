"""LLM client interface and shared schema."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.config import Settings, get_settings

PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "answer_v1.txt"

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answerable": {"type": "boolean"},
        "answer": {"type": "string"},
        "used_chunk_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answerable", "answer", "used_chunk_ids"],
    "additionalProperties": False,
}


class LLMUnavailableError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class LLMClient(Protocol):
    def complete_json(self, system: str, user: str, schema: dict) -> dict: ...


class UnavailableLLMClient:
    def __init__(self, reason: str = "missing_api_key"):
        self.reason = reason
        self.calls: list[dict] = []

    def complete_json(self, system: str, user: str, schema: dict) -> dict:
        self.calls.append({"system": system, "user": user, "schema": schema})
        raise LLMUnavailableError(self.reason)


def load_system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8").strip()


def get_llm_client(settings: Settings | None = None) -> LLMClient:
    settings = settings or get_settings()
    if settings.llm_provider != "groq":
        return UnavailableLLMClient("unsupported_provider")
    if not settings.llm_api_key.get_secret_value().strip():
        return UnavailableLLMClient("missing_api_key")
    from app.llm.groq_client import GroqClient
    return GroqClient(settings)
