"""Validate LLM JSON against retrieved chunks and response rules."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.models import Chunk
from app.pipeline.classifier import _strip_phrases
from app.pipeline.resolver import normalize_query
from app.pipeline.rules import load_intents
from app.sources import get_registry
from app.text import contains_url, count_sentences

_NUMBER_RE = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
MAX_SENTENCES = 3


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    reason: str = ""
    answer: str = ""
    used_chunks: tuple[Chunk, ...] = ()
    unanswerable: bool = False


def extract_numbers(text: str) -> set[str]:
    return {match.replace(",", "") for match in _NUMBER_RE.findall(text)}


def _schema_ok(payload: dict) -> str | None:
    if not isinstance(payload, dict):
        return "response is not an object"
    if set(payload) != {"answerable", "answer", "used_chunk_ids"}:
        return "response fields do not match the schema"
    if not isinstance(payload["answerable"], bool):
        return "answerable must be a boolean"
    if not isinstance(payload["answer"], str):
        return "answer must be a string"
    ids = payload["used_chunk_ids"]
    if not isinstance(ids, list) or any(not isinstance(item, str) for item in ids):
        return "used_chunk_ids must be a list of strings"
    return None


def _contains_phrase(normalized: str, phrase: str) -> bool:
    needle = normalize_query(phrase)
    if not needle:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", normalized))


def _compliance_reason(answer: str, used_chunks: tuple[Chunk, ...]) -> str | None:
    intents = load_intents()
    quoted = normalize_query(" ".join(
        f"{chunk.text} {chunk.fallback_answer}" for chunk in used_chunks))
    answer_norm = normalize_query(answer)
    advisory = _strip_phrases(answer_norm, intents.get("advisory_exceptions") or [])
    for phrase in intents["advisory"]:
        if _contains_phrase(advisory, phrase) and not _contains_phrase(quoted, phrase):
            return "answer contains advisory wording"
    performance = _strip_phrases(
        answer_norm, intents.get("performance_exceptions") or [])
    quoted_perf = _strip_phrases(
        quoted, intents.get("performance_exceptions") or [])
    for phrase in intents["performance"]:
        if _contains_phrase(performance, phrase) and not _contains_phrase(quoted_perf, phrase):
            return "answer contains performance wording"
    return None


def validate_answer(
    payload: dict,
    retrieved: list[Chunk] | tuple[Chunk, ...],
    scheme_id: str | None = None,
) -> ValidationResult:
    schema_error = _schema_ok(payload if isinstance(payload, dict) else {})
    if schema_error:
        return ValidationResult(ok=False, reason=schema_error)

    if payload["answerable"] is False:
        return ValidationResult(ok=False, reason="model marked the question unanswerable",
                                unanswerable=True)

    retrieved_ids = {chunk.chunk_id: chunk for chunk in retrieved}
    used_ids = payload["used_chunk_ids"]
    if not used_ids:
        return ValidationResult(ok=False, reason="used_chunk_ids is empty")
    if any(chunk_id not in retrieved_ids for chunk_id in used_ids):
        return ValidationResult(ok=False, reason="used_chunk_ids includes an unknown chunk")
    used = tuple(retrieved_ids[chunk_id] for chunk_id in used_ids)

    answer = " ".join(payload["answer"].split())
    if not answer:
        return ValidationResult(ok=False, reason="answer is empty")
    if count_sentences(answer) > MAX_SENTENCES:
        return ValidationResult(ok=False, reason="answer exceeds three sentences")
    if contains_url(answer):
        return ValidationResult(ok=False, reason="answer contains a URL")

    allowed_numbers = set()
    for chunk in used:
        allowed_numbers |= extract_numbers(chunk.text)
        allowed_numbers |= extract_numbers(chunk.fallback_answer)
    if scheme_id and scheme_id != "general":
        try:
            allowed_numbers |= extract_numbers(get_registry().scheme(scheme_id).name)
        except KeyError:
            pass
    invented = extract_numbers(answer) - allowed_numbers
    if invented:
        return ValidationResult(ok=False, reason="answer contains a number that is not in the source")

    compliance = _compliance_reason(answer, used)
    if compliance:
        return ValidationResult(ok=False, reason=compliance)

    return ValidationResult(ok=True, answer=answer, used_chunks=used)
