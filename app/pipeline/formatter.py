"""Attach one allowlisted citation and the source footer to every response."""

from __future__ import annotations

import re
from datetime import date

from app.config import get_settings
from app.ingest.snapshot import SnapshotError, load_active
from app.models import AskResponse, Chunk, ResponseType, SourceLink
from app.pipeline.resolver import Resolution, normalize_query
from app.pipeline.rules import load_intents, load_responses
from app.sources import Registry, get_registry
from app.text import contains_url, count_sentences

MAX_SENTENCES = 3


class FormatterError(ValueError):
    pass


def format_updated(day: date) -> str:
    return f"{day.day} {day.strftime('%b %Y')}"


def footer_for(day: date) -> str:
    return f"Last updated from sources: {format_updated(day)}"


def format_response(
    response_type: ResponseType,
    answer: str,
    source_url: str,
    source_name: str,
    last_updated: date,
    registry: Registry | None = None,
) -> AskResponse:
    registry = registry or get_registry()
    text = " ".join(answer.split())
    if not text:
        raise FormatterError("empty answer")
    if count_sentences(text) > MAX_SENTENCES:
        raise FormatterError("answer exceeds three sentences")
    if contains_url(text):
        raise FormatterError("answer contains a URL")
    if not registry.is_allowed(source_url):
        raise FormatterError(f"citation is not allowlisted: {source_url}")
    return AskResponse(
        type=response_type,
        answer=text,
        source_url=source_url,
        source_name=source_name,
        last_updated=last_updated,
        footer=footer_for(last_updated),
    )


def format_answer(answer: str, chunk: Chunk, registry: Registry | None = None) -> AskResponse:
    return format_response(
        "answer", answer, chunk.source_url, chunk.source_name, chunk.last_updated, registry)


def _link_response(response_type: ResponseType, message: str, link: SourceLink,
                   registry: Registry | None = None) -> AskResponse:
    return format_response(
        response_type, message, link.url, link.source_name, link.verified_on, registry)


def _uses_amfi(question: str) -> bool:
    normalized = normalize_query(question)
    for phrase in load_intents().get("refusal_amfi_signals") or []:
        needle = normalize_query(phrase)
        if needle and re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", normalized):
            return True
    return False


def refusal_response(question: str, registry: Registry | None = None) -> AskResponse:
    registry = registry or get_registry()
    templates = load_responses()["refusal"]
    if _uses_amfi(question):
        return _link_response("refusal", templates["costs"],
                              registry.sources.links["education_costs"], registry)
    return _link_response("refusal", templates["default"],
                          registry.sources.links["education_default"], registry)


def performance_response(scheme_id: str | None = None,
                         registry: Registry | None = None) -> AskResponse:
    registry = registry or get_registry()
    templates = load_responses()["performance"]
    if scheme_id and scheme_id != "general":
        scheme = registry.scheme(scheme_id)
        key = scheme.factsheet
        link = registry.sources.factsheets[key]
        return _link_response("performance", templates[key], link, registry)
    link = registry.sources.factsheets["main"]
    return _link_response("performance", templates["generic"], link, registry)


def pii_blocked_response(registry: Registry | None = None) -> AskResponse:
    registry = registry or get_registry()
    return _link_response(
        "pii_blocked", load_responses()["pii_blocked"],
        registry.sources.links["education_default"], registry)


def clarification_response(resolution: Resolution,
                           registry: Registry | None = None) -> AskResponse:
    registry = registry or get_registry()
    templates = load_responses()["clarification"]
    kind = resolution.clarification or "no_scheme"
    message = templates[kind]
    if "{candidates}" in message:
        names = resolution.candidates or ("a listed scheme",)
        if len(names) == 1:
            joined = names[0]
        elif len(names) == 2:
            joined = f"{names[0]} and {names[1]}"
        else:
            joined = ", ".join(names[:-1]) + f", and {names[-1]}"
        message = message.replace("{candidates}", joined)
    return _link_response(
        "clarification", message, registry.sources.links["amc_home"], registry)


def out_of_scope_response(scope_reason: str | None = None,
                          registry: Registry | None = None) -> AskResponse:
    registry = registry or get_registry()
    templates = load_responses()["out_of_scope"]
    if scope_reason == "unsupported_hdfc":
        return _link_response(
            "out_of_scope", templates["hdfc"],
            registry.sources.links["amc_home"], registry)
    return _link_response(
        "out_of_scope", templates["other"],
        registry.sources.links["education_costs"], registry)


def _scheme_updated(scheme_id: str, registry: Registry) -> date:
    try:
        for chunk in load_active(get_settings().snapshot_dir).chunks:
            if chunk.scheme_id == scheme_id:
                return chunk.last_updated
    except (OSError, SnapshotError, ValueError):
        pass
    return registry.sources.links["amc_home"].verified_on


def not_found_response(scheme_id: str | None = None,
                       registry: Registry | None = None) -> AskResponse:
    registry = registry or get_registry()
    templates = load_responses()["not_found"]
    if scheme_id and scheme_id != "general":
        scheme = registry.scheme(scheme_id)
        return format_response(
            "not_found", templates["scheme"], scheme.url, "Groww",
            _scheme_updated(scheme_id, registry), registry)
    return _link_response(
        "not_found", templates["general"],
        registry.sources.links["amc_home"], registry)


def ui_text() -> dict:
    return dict(load_responses()["ui"])
