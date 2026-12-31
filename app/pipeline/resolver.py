"""Resolve a question to one scheme, a general topic, or a fixed outcome."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from rapidfuzz import fuzz

from app.pipeline.rules import load_intents
from app.sources import Registry, get_registry

GENERAL = "general"

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
_SPACE_RE = re.compile(r"\s+")
_JOIN_RES = (
    (re.compile(r"\bmid\s*cap\b"), "midcap"),
    (re.compile(r"\bsmall\s*cap\b"), "smallcap"),
    (re.compile(r"\blarge\s*cap\b"), "largecap"),
    (re.compile(r"\bmulti\s*cap\b"), "multicap"),
    (re.compile(r"\bflexi\s*cap\b"), "flexicap"),
    (re.compile(r"\bnifty\s*50\b"), "nifty50"),
    (re.compile(r"\btop\s*100\b"), "top100"),
    (re.compile(r"\btax\s*saver\b"), "taxsaver"),
    (re.compile(r"\block\s*in\b"), "lockin"),
    (re.compile(r"\bfund\s+of\s+funds?\b"), "fof"),
    (re.compile(r"\betf\s+fof\b"), "etffof"),
)

ResolveStatus = Literal["resolved", "clarification", "out_of_scope"]


@dataclass(frozen=True)
class Resolution:
    status: ResolveStatus
    scheme_id: str | None = None
    candidates: tuple[str, ...] = ()
    clarification: str | None = None
    scope_reason: str | None = None


def normalize_query(text: str) -> str:
    text = text.lower().replace("&", " and ")
    text = _PUNCT_RE.sub(" ", text)
    text = _SPACE_RE.sub(" ", text).strip()
    for pattern, joined in _JOIN_RES:
        text = pattern.sub(joined, text)
    return text


def _has_any(normalized: str, phrases: list[str]) -> bool:
    for phrase in sorted(phrases, key=lambda p: len(normalize_query(p)), reverse=True):
        needle = normalize_query(phrase)
        if needle and re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", normalized):
            return True
    return False


def other_amc_named(text: str, intents: dict | None = None) -> bool:
    intents = intents or load_intents()
    return _has_any(normalize_query(text), intents["other_amcs"])


def unsupported_hdfc_named(text: str, intents: dict | None = None) -> bool:
    intents = intents or load_intents()
    return _has_any(normalize_query(text), intents["unsupported_hdfc"])


def unsupported_plan_named(text: str, intents: dict | None = None) -> bool:
    intents = intents or load_intents()
    return _has_any(normalize_query(text), intents.get("unsupported_plans", []))


def _alias_index(registry: Registry) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for scheme in registry.schemes:
        names = (scheme.name, scheme.id.replace("-", " "), *scheme.aliases)
        for name in names:
            alias = normalize_query(name)
            if alias:
                pairs.append((alias, scheme.id))
    pairs.sort(key=lambda item: len(item[0]), reverse=True)
    # Drop duplicate aliases, keeping the longest-first order.
    seen: set[str] = set()
    unique = []
    for alias, scheme_id in pairs:
        key = f"{alias}|{scheme_id}"
        if key in seen:
            continue
        seen.add(key)
        unique.append((alias, scheme_id))
    return unique


def match_aliases(text: str, registry: Registry | None = None) -> tuple[str, ...]:
    registry = registry or get_registry()
    normalized = normalize_query(text)
    found: list[str] = []
    consumed = normalized
    for alias, scheme_id in _alias_index(registry):
        pattern = re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)")
        if pattern.search(consumed):
            if scheme_id not in found:
                found.append(scheme_id)
            consumed = pattern.sub(" ", consumed)
            consumed = _SPACE_RE.sub(" ", consumed).strip()
    return tuple(found)


def _best_window_score(text: str, alias: str) -> float:
    tokens = text.split()
    alias_tokens = alias.split()
    if not tokens or not alias_tokens:
        return 0.0
    n = len(alias_tokens)
    best = 0.0
    widths = {n}
    if n > 1:
        widths.add(n - 1)
    widths.add(n + 1)
    for width in widths:
        if width <= 0 or width > len(tokens):
            continue
        for i in range(len(tokens) - width + 1):
            window = " ".join(tokens[i:i + width])
            best = max(best, float(fuzz.ratio(alias, window)))
    return best


def fuzzy_matches(text: str, registry: Registry | None = None,
                  intents: dict | None = None) -> list[tuple[str, float]]:
    registry = registry or get_registry()
    intents = intents or load_intents()
    threshold = float(intents.get("fuzzy_threshold", 88))
    normalized = normalize_query(text)
    scores: dict[str, float] = {}
    for scheme in registry.schemes:
        names = (scheme.name, *scheme.aliases)
        best = 0.0
        for name in names:
            alias = normalize_query(name)
            if len(alias) < 4:
                continue
            best = max(best, _best_window_score(normalized, alias))
        if best >= threshold:
            scores[scheme.id] = best
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)


def ambiguous_candidates(text: str, intents: dict) -> tuple[str, ...]:
    normalized = normalize_query(text)
    groups = intents.get("ambiguous") or {}
    for phrase, ids in sorted(groups.items(), key=lambda item: len(item[0]), reverse=True):
        needle = normalize_query(phrase)
        if needle and re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", normalized):
            return tuple(ids)
    return ()


def _is_general_topic(topics: tuple[str, ...], intents: dict) -> bool:
    general = set(intents.get("general_topics") or [])
    return any(topic in general for topic in topics)


def _mentions_lock_in_or_elss(normalized: str) -> bool:
    return bool(re.search(r"(?<!\w)(lockin|elss|taxsaver)(?!\w)", normalized))


def resolve(text: str, topics: tuple[str, ...] = (),
            registry: Registry | None = None) -> Resolution:
    registry = registry or get_registry()
    intents = load_intents()
    normalized = normalize_query(text)

    if other_amc_named(text, intents):
        return Resolution(status="out_of_scope", scope_reason="other_amc")
    if unsupported_hdfc_named(text, intents):
        return Resolution(status="out_of_scope", scope_reason="unsupported_hdfc")

    if _is_general_topic(topics, intents):
        return Resolution(status="resolved", scheme_id=GENERAL)

    matched = match_aliases(text, registry)
    if not matched:
        fuzzy = fuzzy_matches(text, registry, intents)
        if fuzzy:
            lead = float(intents.get("fuzzy_lead", 4))
            if len(fuzzy) == 1 or fuzzy[0][1] - fuzzy[1][1] >= lead:
                matched = (fuzzy[0][0],)
            else:
                ids = tuple(scheme_id for scheme_id, _ in fuzzy)
                names = tuple(registry.scheme(i).name for i in ids)
                return Resolution(status="clarification", candidates=names,
                                  clarification="ambiguous")

    if not matched:
        ambiguous = ambiguous_candidates(text, intents)
        if ambiguous:
            names = tuple(registry.scheme(i).name for i in ambiguous)
            return Resolution(status="clarification", candidates=names,
                              clarification="ambiguous")
        if _mentions_lock_in_or_elss(normalized):
            matched = (intents.get("lock_in_default_scheme", "elss"),)

    if unsupported_plan_named(text, intents) and not _is_general_topic(topics, intents):
        if len(matched) <= 1:
            return Resolution(status="clarification", scheme_id=matched[0] if matched else None,
                              clarification="plan")

    if len(matched) > 1:
        names = tuple(registry.scheme(i).name for i in matched)
        return Resolution(status="clarification", candidates=names,
                          clarification="multiple")
    if len(matched) == 1:
        return Resolution(status="resolved", scheme_id=matched[0])
    return Resolution(status="clarification", clarification="no_scheme")


def mentions_supported_scheme(text: str, registry: Registry | None = None) -> bool:
    registry = registry or get_registry()
    if match_aliases(text, registry):
        return True
    return bool(fuzzy_matches(text, registry))
