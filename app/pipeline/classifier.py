"""Rule-based intent classifier. Strictest matching intent wins."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.models import Intent
from app.pipeline.resolver import (
    mentions_supported_scheme,
    normalize_query,
    other_amc_named,
    unsupported_hdfc_named,
    ambiguous_candidates,
)
from app.pipeline.rules import load_intents
from app.sources import Registry, get_registry


@dataclass(frozen=True)
class Classification:
    intent: Intent
    topics: tuple[str, ...] = ()
    scope_reason: str | None = None


def _strip_phrases(normalized: str, phrases: list[str]) -> str:
    text = normalized
    for phrase in sorted(phrases, key=lambda p: len(normalize_query(p)), reverse=True):
        needle = normalize_query(phrase)
        if not needle:
            continue
        text = re.sub(rf"(?<!\w){re.escape(needle)}(?!\w)", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _contains(normalized: str, phrase: str) -> bool:
    needle = normalize_query(phrase)
    if not needle:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", normalized))


def _matched_phrases(normalized: str, phrases: list[str]) -> bool:
    return any(_contains(normalized, phrase) for phrase in phrases)


def detect_topics(text: str, intents: dict | None = None) -> tuple[str, ...]:
    intents = intents or load_intents()
    normalized = normalize_query(text)
    found: list[str] = []
    # Longer phrases first so "capital gains statement" wins over "statement".
    ranked: list[tuple[int, str, str]] = []
    for topic, phrases in intents["topics"].items():
        for phrase in phrases:
            ranked.append((len(normalize_query(phrase)), topic, phrase))
    ranked.sort(reverse=True)
    occupied = normalized
    for _, topic, phrase in ranked:
        needle = normalize_query(phrase)
        if not needle:
            continue
        pattern = re.compile(rf"(?<!\w){re.escape(needle)}(?!\w)")
        if pattern.search(occupied):
            if topic not in found:
                found.append(topic)
            occupied = pattern.sub(" ", occupied)
    # Prefer specific statement topics over the generic "statements" bucket.
    specific = [t for t in found if t != "statements"]
    return tuple(specific or found)


def classify(text: str, registry: Registry | None = None) -> Classification:
    registry = registry or get_registry()
    intents = load_intents()
    normalized = normalize_query(text)
    topics = detect_topics(text, intents)

    advisory_text = _strip_phrases(normalized, intents.get("advisory_exceptions") or [])
    if _matched_phrases(advisory_text, intents["advisory"]):
        return Classification(intent="advisory", topics=topics)

    performance_text = _strip_phrases(
        normalized, intents.get("performance_exceptions") or [])
    if _matched_phrases(performance_text, intents["performance"]):
        return Classification(intent="performance", topics=topics)

    if other_amc_named(text, intents):
        return Classification(intent="out_of_scope", topics=topics, scope_reason="other_amc")
    if unsupported_hdfc_named(text, intents):
        return Classification(intent="out_of_scope", topics=topics,
                              scope_reason="unsupported_hdfc")

    if (topics or mentions_supported_scheme(text, registry)
            or ambiguous_candidates(text, intents)):
        return Classification(intent="factual", topics=topics)
    return Classification(intent="out_of_scope", topics=topics, scope_reason="unknown")
