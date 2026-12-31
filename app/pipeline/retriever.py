"""Retrieve chunks for one scheme from a single source document."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, Protocol

from app.config import Settings, get_settings
from app.models import Chunk
from app.pipeline.classifier import detect_topics
from app.pipeline.resolver import normalize_query

STATEMENT_TOPICS = (
    "account_statement",
    "account_statement_whatsapp",
    "account_statement_info",
    "capital_gains_statement",
    "consolidated_statement",
    "other_statements",
)
SCHEME_TOPICS = (
    "expense_ratio",
    "exit_load",
    "min_sip",
    "min_lumpsum",
    "lock_in",
    "riskometer",
    "benchmark",
    "fund_manager",
    "aum",
    "objective",
)
OFF_CORPUS = (
    "nav",
    "net asset value",
    "holding",
    "holdings",
    "hold",
    "holds",
    "stock",
    "stocks",
    "portfolio",
    "tax",
    "taxation",
    "weather",
)
OVERVIEW = (
    "tell me about",
    "overview",
    "about this fund",
    "about the fund",
    "about this scheme",
)


class SearchHit(Protocol):
    chunk: Chunk
    similarity: float


class ChunkStore(Protocol):
    def chunks_for(self, scheme_id: str, topic: str | None = None) -> list[Chunk]: ...
    def search(self, query: str, scheme_id: str, k: int) -> list[SearchHit]: ...


@dataclass(frozen=True)
class RetrievalResult:
    status: Literal["ok", "not_found"]
    chunks: tuple[Chunk, ...] = ()
    topics: tuple[str, ...] = ()

    @property
    def top(self) -> Chunk | None:
        return self.chunks[0] if self.chunks else None

    @property
    def topic_detected(self) -> bool:
        return bool(self.topics)


def _contains(normalized: str, phrase: str) -> bool:
    needle = normalize_query(phrase)
    return bool(needle and re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", normalized))


def _has_any(normalized: str, phrases: tuple[str, ...]) -> bool:
    return any(_contains(normalized, phrase) for phrase in phrases)


def expand_topics(question: str, topics: tuple[str, ...], scheme_id: str) -> tuple[str, ...]:
    """Apply statement, cost, and minimum-investment retrieval rules."""
    normalized = normalize_query(question)
    found = list(topics)

    if "account_statement_whatsapp" in found or "account_statement_info" in found:
        found = [topic for topic in found if topic != "account_statement"]

    if scheme_id == "general":
        found = [topic for topic in found if topic not in SCHEME_TOPICS]
        if _has_any(normalized, ("charge", "charges", "fee", "fees", "cost")) and (
            "account_statement" in found or "statements" in found or "account statement" in normalized
        ):
            if "account_statement_info" not in found:
                found.append("account_statement_info")
            found = [topic for topic in found if topic not in {"account_statement", "statements"}]

    explicit_cost = _has_any(normalized, (
        "expense ratio", "total expense ratio", "ter", "exit load", "exitload",
    ))
    if scheme_id != "general" and not explicit_cost and _has_any(
        normalized, ("charge", "charges", "fee", "fees", "cost", "costs")
    ):
        for topic in ("expense_ratio", "exit_load"):
            if topic not in found:
                found.append(topic)

    has_sip = _has_any(normalized, ("sip", "systematic investment"))
    has_lump = _has_any(normalized, ("lump sum", "lumpsum", "one time investment", "one-time investment"))
    if scheme_id != "general" and not has_sip and not has_lump and _has_any(
        normalized, ("minimum investment", "min investment", "minimum purchase")
    ):
        for topic in ("min_sip", "min_lumpsum"):
            if topic not in found:
                found.append(topic)

    return tuple(found)


def _lookup_topics(topics: tuple[str, ...]) -> tuple[str, ...]:
    if topics == ("statements",):
        return STATEMENT_TOPICS
    expanded: list[str] = []
    for topic in topics:
        if topic == "statements":
            expanded.extend(STATEMENT_TOPICS)
        elif topic not in expanded:
            expanded.append(topic)
    return tuple(expanded)


def _unique(chunks: list[Chunk]) -> list[Chunk]:
    seen: set[str] = set()
    ordered: list[Chunk] = []
    for chunk in chunks:
        if chunk.chunk_id not in seen:
            seen.add(chunk.chunk_id)
            ordered.append(chunk)
    return ordered


def retrieve(
    question: str,
    scheme_id: str,
    store: ChunkStore,
    settings: Settings | None = None,
    topics: tuple[str, ...] | None = None,
) -> RetrievalResult:
    settings = settings or get_settings()
    topics = detect_topics(question) if topics is None else topics
    topics = expand_topics(question, topics, scheme_id)
    lookup = _lookup_topics(topics)
    hits = store.search(question, scheme_id, max(settings.top_k, 8))
    similarity = {hit.chunk.chunk_id: hit.similarity for hit in hits}
    normalized = normalize_query(question)

    selected: list[Chunk] = []
    if lookup:
        for topic in lookup:
            found = store.chunks_for(scheme_id, topic)
            if not found and topic not in STATEMENT_TOPICS:
                return RetrievalResult(status="not_found", topics=topics)
            selected.extend(found)
        selected = _unique(selected)
        if not selected:
            return RetrievalResult(status="not_found", topics=topics)
        selected.sort(key=lambda c: (-similarity.get(c.chunk_id, 0.0), c.chunk_id))
    else:
        corpus_text = normalized.replace("taxsaver", " ").replace("tax saver", " ")
        if _has_any(corpus_text, OFF_CORPUS):
            return RetrievalResult(status="not_found", topics=topics)
        if _has_any(normalized, OVERVIEW):
            selected = store.chunks_for(scheme_id, "objective")
        if not selected:
            if not hits or hits[0].similarity < settings.min_similarity:
                return RetrievalResult(status="not_found", topics=topics)
            selected = [hit.chunk for hit in hits]

    top_source = selected[0].source_id
    same_source = [chunk for chunk in selected if chunk.source_id == top_source]
    seen = {chunk.chunk_id for chunk in same_source}
    for hit in hits:
        if len(same_source) >= settings.top_k:
            break
        chunk = hit.chunk
        if chunk.scheme_id != scheme_id or chunk.source_id != top_source:
            continue
        if chunk.chunk_id not in seen:
            same_source.append(chunk)
            seen.add(chunk.chunk_id)

    return RetrievalResult(
        status="ok",
        chunks=tuple(same_source[: settings.top_k]),
        topics=topics,
    )
