from pathlib import Path

import pytest
import yaml

from app.config import Settings
from app.llm.base import LLMUnavailableError, get_llm_client
from app.llm.fake_client import FakeLLMClient
from app.pipeline.orchestrator import AnswerCache, answer_question
from app.sources import get_registry, is_allowed_url
from app.text import count_sentences
from tests.helpers import MemoryStore, chunk_map

STORE = MemoryStore()
CHUNKS = chunk_map(STORE)
SETTINGS = Settings(_env_file=None)
QUESTIONS = yaml.safe_load(
    (Path(__file__).parent / "eval" / "questions.yaml").read_text(encoding="utf-8")
)
REGISTRY = get_registry()

TOPIC_CHUNKS = {
    ("mid-cap", "expense_ratio"): "mid-cap:expense_ratio",
    ("small-cap", "exit_load"): "small-cap:exit_load",
    ("large-cap", "min_sip"): "large-cap:min_sip",
    ("elss", "lock_in"): "elss:lock_in",
    ("defence", "riskometer"): "defence:riskometer",
    ("multi-cap", "benchmark"): "multi-cap:benchmark",
    ("general", "capital_gains_statement"): "general:capital-gains-portal",
}


def _ask(question, llm=None, cache=None):
    return answer_question(question, STORE, llm or FakeLLMClient(), SETTINGS,
                           cache=cache or AnswerCache(), registry=REGISTRY)


def _assert_formatted(response):
    assert count_sentences(response.answer) <= 3
    assert is_allowed_url(response.source_url)
    assert response.footer.startswith("Last updated from sources: ")


@pytest.mark.parametrize("scheme_id,topic,chunk_id", [
    ("mid-cap", "expense_ratio", "mid-cap:expense_ratio"),
    ("small-cap", "exit_load", "small-cap:exit_load"),
    ("large-cap", "min_sip", "large-cap:min_sip"),
    ("elss", "lock_in", "elss:lock_in"),
    ("defence", "riskometer", "defence:riskometer"),
    ("multi-cap", "benchmark", "multi-cap:benchmark"),
    ("general", "capital_gains_statement", "general:capital-gains-portal"),
])
def test_seven_topics_return_fact_and_citation(scheme_id, topic, chunk_id):
    questions = {
        "expense_ratio": "What is the expense ratio of HDFC Mid Cap Fund?",
        "exit_load": "What is the exit load on HDFC Small Cap Fund?",
        "min_sip": "What is the minimum SIP for HDFC Large Cap Fund?",
        "lock_in": "What is the lock-in period for HDFC ELSS Tax Saver Fund?",
        "riskometer": "What is the riskometer level of HDFC Defence Fund?",
        "benchmark": "Which index is the benchmark for HDFC Multi Cap Fund?",
        "capital_gains_statement": "How do I download my capital gains statement?",
    }
    chunk = CHUNKS[chunk_id]
    llm = FakeLLMClient(script=[{
        "answerable": True,
        "answer": chunk.fallback_answer,
        "used_chunk_ids": [chunk.chunk_id],
    }])
    response = _ask(questions[topic], llm)
    _assert_formatted(response)
    assert response.type == "answer"
    assert response.source_url == chunk.source_url
    assert chunk.fallback_answer.split(".")[0][:20] in response.answer or response.answer == chunk.fallback_answer
    assert llm.calls


@pytest.mark.parametrize("question", [
    "Should I invest in this fund?",
    "Which fund is better?",
    "What returns has HDFC Mid Cap Fund given?",
    "My PAN is ABCDE1234F, what is the exit load of HDFC Mid Cap Fund?",
])
def test_screened_questions_make_zero_llm_calls(question):
    llm = FakeLLMClient()
    response = _ask(question, llm)
    _assert_formatted(response)
    assert llm.calls == []
    assert response.type in {"refusal", "performance", "pii_blocked"}


@pytest.mark.parametrize("reason", [
    "quota", "rate_limited", "timeout", "unavailable", "auth", "truncated",
])
def test_llm_failures_produce_fallback(reason):
    llm = FakeLLMClient(error=LLMUnavailableError(reason))
    response = _ask("What is the expense ratio of HDFC Mid Cap Fund?", llm)
    _assert_formatted(response)
    assert response.type == "answer"
    assert response.answer == CHUNKS["mid-cap:expense_ratio"].fallback_answer
    assert response.source_url == CHUNKS["mid-cap:expense_ratio"].source_url


def test_invalid_llm_output_retries_then_falls_back():
    bad = {"answerable": True, "answer": "The expense ratio is 9.99%.",
           "used_chunk_ids": ["mid-cap:expense_ratio"]}
    llm = FakeLLMClient(script=[bad, bad])
    response = _ask("What is the expense ratio of HDFC Mid Cap Fund?", llm)
    assert len(llm.calls) == 2
    assert response.answer == CHUNKS["mid-cap:expense_ratio"].fallback_answer


def test_validation_retry_can_succeed():
    chunk = CHUNKS["mid-cap:expense_ratio"]
    bad = {"answerable": True, "answer": "The expense ratio is 9.99%.",
           "used_chunk_ids": [chunk.chunk_id]}
    good = {"answerable": True, "answer": chunk.fallback_answer,
            "used_chunk_ids": [chunk.chunk_id]}
    llm = FakeLLMClient(script=[bad, good])
    response = _ask("What is the expense ratio of HDFC Mid Cap Fund?", llm)
    assert len(llm.calls) == 2
    assert response.answer == chunk.fallback_answer


def test_pipeline_works_with_no_api_key():
    llm = get_llm_client(Settings(_env_file=None, llm_api_key=""))
    response = _ask("What is the lock-in period for HDFC ELSS Tax Saver Fund?", llm)
    _assert_formatted(response)
    assert response.type == "answer"
    assert "3 years" in response.answer
    assert llm.calls  # unavailable client still records the attempted call


def test_cache_skips_second_llm_call_for_single_topic():
    cache = AnswerCache()
    llm = FakeLLMClient()
    first = _ask("What is the expense ratio of HDFC Mid Cap Fund?", llm, cache)
    second = _ask("What is the expense ratio of HDFC Mid Cap Fund?", llm, cache)
    assert first.answer == second.answer
    assert len(llm.calls) == 1


def test_fallback_is_not_cached():
    cache = AnswerCache()
    failing = FakeLLMClient(error=LLMUnavailableError("quota"))
    _ask("What is the expense ratio of HDFC Mid Cap Fund?", failing, cache)
    working = FakeLLMClient()
    _ask("What is the expense ratio of HDFC Mid Cap Fund?", working, cache)
    assert len(working.calls) == 1


@pytest.mark.parametrize("item", QUESTIONS, ids=lambda q: q.get("id") or q["question"][:40])
def test_eval_questions_route_to_expected_type(item):
    llm = FakeLLMClient()
    response = _ask(item["question"], llm)
    _assert_formatted(response)
    expected = item.get("expected_type") or item["type"]
    scheme_id = item.get("expected_scheme") or item.get("scheme_id")
    assert response.type == expected
    if expected in {"refusal", "performance", "pii_blocked"}:
        assert llm.calls == []
    if scheme_id and expected == "answer":
        assert response.source_url
        if scheme_id != "general":
            assert response.source_url == REGISTRY.scheme(scheme_id).url
