import pytest

from app.pipeline.classifier import detect_topics
from app.pipeline.resolver import resolve
from app.sources import get_registry

REGISTRY = get_registry()


def _resolve(question: str):
    return resolve(question, detect_topics(question), REGISTRY)


@pytest.mark.parametrize("scheme", REGISTRY.schemes, ids=lambda s: s.id)
def test_each_alias_resolves(scheme):
    for alias in scheme.aliases:
        result = _resolve(f"What is the expense ratio of {alias}?")
        assert result.status == "resolved", alias
        assert result.scheme_id == scheme.id, alias


@pytest.mark.parametrize("scheme", REGISTRY.schemes, ids=lambda s: s.id)
def test_display_name_resolves(scheme):
    result = _resolve(f"What is the exit load of {scheme.name}?")
    assert result.status == "resolved"
    assert result.scheme_id == scheme.id


def test_nifty_50_equal_weight_is_out_of_scope():
    result = _resolve("What is the expense ratio of nifty 50 equal weight?")
    assert result.status == "out_of_scope"
    assert result.scope_reason == "unsupported_hdfc"


@pytest.mark.parametrize("question,reason", [
    ("Expense ratio of SBI Small Cap Fund", "other_amc"),
    ("ICICI Prudential Bluechip expense ratio", "other_amc"),
    ("HDFC Balanced Advantage Fund exit load", "unsupported_hdfc"),
    ("HDFC Nifty Next 50 index fund expense ratio", "unsupported_hdfc"),
    ("HDFC Large and Mid Cap Fund SIP", "unsupported_hdfc"),
])
def test_unsupported_names(question, reason):
    result = _resolve(question)
    assert result.status == "out_of_scope"
    assert result.scope_reason == reason


def test_statement_question_is_general_even_with_scheme():
    result = _resolve("How do I download the capital gains statement for HDFC Mid Cap Fund?")
    assert result.status == "resolved"
    assert result.scheme_id == "general"


def test_lock_in_without_scheme_defaults_to_elss():
    result = _resolve("What is the lock-in period?")
    assert result.status == "resolved"
    assert result.scheme_id == "elss"


def test_two_schemes_need_clarification():
    result = _resolve("What is the expense ratio of HDFC Mid Cap Fund and HDFC Small Cap Fund?")
    assert result.status == "clarification"
    assert result.clarification == "multiple"


def test_hdfc_index_fund_is_ambiguous():
    result = _resolve("What is the expense ratio of HDFC index fund?")
    assert result.status == "clarification"
    assert result.clarification == "ambiguous"
    assert set(result.candidates) == {
        "HDFC NIFTY 50 Index Fund", "HDFC BSE Sensex Index Fund"}


def test_missing_scheme_asks_for_name():
    result = _resolve("What is the exit load?")
    assert result.status == "clarification"
    assert result.clarification == "no_scheme"


def test_follow_up_without_scheme_asks_for_name():
    result = _resolve("What is its exit load?")
    assert result.status == "clarification"
    assert result.clarification == "no_scheme"


def test_regular_plan_is_explained():
    result = _resolve("What is the expense ratio of HDFC Mid Cap Fund Regular plan?")
    assert result.status == "clarification"
    assert result.clarification == "plan"


def test_idcw_plan_is_explained():
    result = _resolve("What is the exit load of HDFC Flexi Cap Fund IDCW?")
    assert result.status == "clarification"
    assert result.clarification == "plan"


def test_typo_resolves_with_fuzzy_match():
    result = _resolve("What is the expense ratio of HDFC Midcapp Fund?")
    assert result.status == "resolved"
    assert result.scheme_id == "mid-cap"
