"""Run the online question flow from screening through a formatted response."""

from __future__ import annotations

import logging

from app.config import Settings, get_settings
from app.llm.base import ANSWER_SCHEMA, LLMClient, LLMUnavailableError, load_system_prompt
from app.models import AskResponse, Chunk
from app.pipeline.classifier import classify
from app.pipeline.formatter import (
    clarification_response,
    format_answer,
    not_found_response,
    out_of_scope_response,
    performance_response,
    pii_blocked_response,
    refusal_response,
)
from app.pipeline.pii import has_pii
from app.pipeline.resolver import resolve
from app.pipeline.retriever import ChunkStore, retrieve
from app.pipeline.validator import validate_answer
from app.sources import Registry, get_registry

log = logging.getLogger(__name__)


class AnswerCache:
    def __init__(self):
        self._items: dict[tuple, AskResponse] = {}

    def get(self, snapshot_id: str, scheme_id: str, chunk_ids: tuple[str, ...]) -> AskResponse | None:
        return self._items.get((snapshot_id, scheme_id, chunk_ids))

    def put(self, snapshot_id: str, scheme_id: str, chunk_ids: tuple[str, ...],
            response: AskResponse) -> None:
        self._items[(snapshot_id, scheme_id, chunk_ids)] = response


_DEFAULT_CACHE = AnswerCache()


def build_user_prompt(question: str, chunks: tuple[Chunk, ...] | list[Chunk],
                      retry_reason: str | None = None) -> str:
    lines = ["<context>"]
    for chunk in chunks:
        lines.append(f"[{chunk.chunk_id}] {chunk.fallback_answer}")
    lines.extend(["</context>", "<question>", question, "</question>"])
    if retry_reason:
        lines.append(f"The previous JSON failed validation because: {retry_reason}.")
        lines.append("Return a corrected JSON object that follows the same rules.")
    return "\n".join(lines)


def _snapshot_id(store: ChunkStore) -> str:
    snapshot = getattr(store, "snapshot", None)
    meta = getattr(snapshot, "meta", None)
    return getattr(meta, "snapshot_id", "unknown")


def _fallback(retrieval, scheme_id: str, registry: Registry) -> AskResponse:
    if retrieval.topic_detected and retrieval.top is not None:
        return format_answer(retrieval.top.fallback_answer, retrieval.top, registry)
    return not_found_response(scheme_id if scheme_id != "general" else None, registry)


def _generate(
    question: str,
    retrieval,
    scheme_id: str,
    llm: LLMClient,
    registry: Registry,
) -> tuple[AskResponse, bool]:
    system = load_system_prompt()
    user = build_user_prompt(question, retrieval.chunks)
    try:
        payload = llm.complete_json(system, user, ANSWER_SCHEMA)
    except LLMUnavailableError as exc:
        log.info("LLM unavailable: %s", exc.reason)
        return _fallback(retrieval, scheme_id, registry), True

    result = validate_answer(payload, retrieval.chunks, scheme_id)
    if not result.ok and not result.unanswerable:
        try:
            retry_user = build_user_prompt(question, retrieval.chunks, result.reason)
            payload = llm.complete_json(system, retry_user, ANSWER_SCHEMA)
            result = validate_answer(payload, retrieval.chunks, scheme_id)
        except LLMUnavailableError as exc:
            log.info("LLM retry unavailable: %s", exc.reason)
            return _fallback(retrieval, scheme_id, registry), True

    if result.ok:
        citation = result.used_chunks[0]
        return format_answer(result.answer, citation, registry), False
    return _fallback(retrieval, scheme_id, registry), True


def answer_question(
    question: str,
    store: ChunkStore,
    llm: LLMClient,
    settings: Settings | None = None,
    cache: AnswerCache | None = None,
    registry: Registry | None = None,
) -> AskResponse:
    settings = settings or get_settings()
    registry = registry or get_registry()
    cache = cache if cache is not None else _DEFAULT_CACHE

    if has_pii(question):
        response = pii_blocked_response(registry)
        log.info("response_type=%s", response.type)
        return response

    classified = classify(question, registry)
    if classified.intent == "advisory":
        response = refusal_response(question, registry)
        log.info("response_type=%s", response.type)
        return response
    if classified.intent == "performance":
        resolved = resolve(question, classified.topics, registry)
        scheme_id = resolved.scheme_id if resolved.status == "resolved" else None
        response = performance_response(scheme_id, registry)
        log.info("response_type=%s scheme_id=%s", response.type, scheme_id)
        return response
    if classified.intent == "out_of_scope":
        response = out_of_scope_response(classified.scope_reason, registry)
        log.info("response_type=%s", response.type)
        return response

    resolved = resolve(question, classified.topics, registry)
    if resolved.status == "out_of_scope":
        response = out_of_scope_response(resolved.scope_reason, registry)
        log.info("response_type=%s", response.type)
        return response
    if resolved.status != "resolved" or not resolved.scheme_id:
        response = clarification_response(resolved, registry)
        log.info("response_type=%s", response.type)
        return response

    scheme_id = resolved.scheme_id
    retrieval = retrieve(question, scheme_id, store, settings, classified.topics)
    if retrieval.status != "ok" or not retrieval.chunks:
        response = not_found_response(None if scheme_id == "general" else scheme_id, registry)
        log.info("response_type=%s scheme_id=%s", response.type, scheme_id)
        return response

    chunk_ids = tuple(chunk.chunk_id for chunk in retrieval.chunks)
    snapshot_id = _snapshot_id(store)
    single_topic = len(classified.topics) == 1
    if single_topic:
        cached = cache.get(snapshot_id, scheme_id, chunk_ids)
        if cached is not None:
            log.info("response_type=%s scheme_id=%s cache=hit", cached.type, scheme_id)
            return cached

    response, used_fallback = _generate(question, retrieval, scheme_id, llm, registry)
    if single_topic and response.type == "answer" and not used_fallback:
        cache.put(snapshot_id, scheme_id, chunk_ids, response)
    log.info("response_type=%s scheme_id=%s", response.type, scheme_id)
    return response
