from datetime import date

import pytest

from app.models import Chunk
from app.pipeline.formatter import (
    FormatterError,
    clarification_response,
    format_answer,
    format_response,
    not_found_response,
    out_of_scope_response,
    performance_response,
    pii_blocked_response,
    refusal_response,
    ui_text,
)
from app.pipeline.resolver import Resolution
from app.pipeline.rules import load_responses
from app.sources import get_registry, is_allowed_url
from app.text import contains_url, count_sentences

REGISTRY = get_registry()
RESPONSES = load_responses()


def _assert_fixed(response):
    assert count_sentences(response.answer) <= 3
    assert not contains_url(response.answer)
    assert is_allowed_url(response.source_url)
    assert response.footer.startswith("Last updated from sources: ")
    assert response.source_name
    assert response.last_updated


def test_responses_yaml_loads():
    assert RESPONSES["ui"]["disclaimer"] == "Facts-only. No investment advice."
    assert len(RESPONSES["ui"]["examples"]) == 3


@pytest.mark.parametrize("factory", [
    lambda: refusal_response("Should I invest in this fund?"),
    lambda: refusal_response("Which fund has the lowest expense ratio?"),
    lambda: performance_response(),
    lambda: performance_response("mid-cap"),
    lambda: performance_response("nifty-50"),
    lambda: pii_blocked_response(),
    lambda: clarification_response(Resolution(status="clarification", clarification="no_scheme")),
    lambda: clarification_response(Resolution(status="clarification", clarification="multiple")),
    lambda: clarification_response(Resolution(
        status="clarification", clarification="ambiguous",
        candidates=("HDFC NIFTY 50 Index Fund", "HDFC BSE Sensex Index Fund"))),
    lambda: clarification_response(Resolution(status="clarification", clarification="plan")),
    lambda: out_of_scope_response("unsupported_hdfc"),
    lambda: out_of_scope_response("other_amc"),
    lambda: out_of_scope_response("unknown"),
    lambda: not_found_response("mid-cap"),
    lambda: not_found_response(),
])
def test_every_fixed_response_meets_policy(factory):
    _assert_fixed(factory())


def test_refusal_uses_sebi_by_default():
    response = refusal_response("Should I invest in this fund?")
    assert response.type == "refusal"
    assert response.source_url == REGISTRY.sources.links["education_default"].url


def test_refusal_uses_amfi_when_costs_are_mentioned():
    response = refusal_response("Which fund has the lowest expense ratio?")
    assert response.source_url == REGISTRY.sources.links["education_costs"].url


def test_performance_names_index_factsheet():
    response = performance_response("gold-fof")
    assert "Index Solutions" in response.answer
    assert response.source_url == REGISTRY.sources.factsheets["index_solutions"].url


def test_pii_response_does_not_repeat_personal_data():
    response = pii_blocked_response()
    assert "ABCDE" not in response.answer
    assert response.type == "pii_blocked"


def test_answer_uses_chunk_citation():
    chunk = Chunk(
        chunk_id="mid-cap:expense_ratio", scheme_id="mid-cap", topic="expense_ratio",
        text="The expense ratio is 0.73%.",
        fallback_answer="The expense ratio of HDFC Mid Cap Fund Direct Growth is 0.73%.",
        source_id="mid-cap",
        source_url=REGISTRY.scheme("mid-cap").url,
        source_name="Groww", last_updated=date(2026, 12, 31),
    )
    response = format_answer(chunk.fallback_answer, chunk)
    _assert_fixed(response)
    assert response.type == "answer"
    assert response.footer == "Last updated from sources: 31 Dec 2026"
    assert response.source_url == chunk.source_url


def test_formatter_rejects_bad_citation_and_long_answers():
    with pytest.raises(FormatterError):
        format_response("answer", "One. Two. Three. Four.",
                        REGISTRY.scheme("elss").url, "Groww", date(2026, 12, 31))
    with pytest.raises(FormatterError):
        format_response("answer", "See https://example.org for details.",
                        REGISTRY.scheme("elss").url, "Groww", date(2026, 12, 31))
    with pytest.raises(FormatterError):
        format_response("answer", "The lock-in is 3 years.",
                        "https://example.org", "Example", date(2026, 12, 31))


def test_ui_text_includes_required_copy():
    ui = ui_text()
    assert ui["welcome"]
    assert ui["disclaimer"] == "Facts-only. No investment advice."
    assert len(ui["examples"]) == 3


def test_not_found_cites_scheme_page():
    response = not_found_response("mid-cap")
    assert response.source_url == REGISTRY.scheme("mid-cap").url
    assert response.source_name == "Groww"
    assert response.footer == "Last updated from sources: 31 Dec 2026"
