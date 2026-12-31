from app.config import Settings
from app.pipeline.classifier import detect_topics
from app.pipeline.retriever import retrieve
from tests.helpers import MemoryStore

STORE = MemoryStore()
SETTINGS = Settings(_env_file=None)


def test_topic_lookup_returns_scheme_chunk():
    result = retrieve("What is the expense ratio of HDFC Mid Cap Fund?",
                      "mid-cap", STORE, SETTINGS)
    assert result.status == "ok"
    assert result.chunks[0].chunk_id == "mid-cap:expense_ratio"
    assert all(c.scheme_id == "mid-cap" for c in result.chunks)
    assert len({c.source_id for c in result.chunks}) == 1


def test_retrieval_never_mixes_schemes():
    result = retrieve("What is the exit load on HDFC Small Cap Fund?",
                      "small-cap", STORE, SETTINGS)
    assert result.status == "ok"
    assert {c.scheme_id for c in result.chunks} == {"small-cap"}


def test_missing_topic_is_not_found():
    store = MemoryStore([c for c in STORE.snapshot.chunks if c.topic != "aum"])
    result = retrieve("What is the AUM of HDFC Mid Cap Fund?", "mid-cap", store, SETTINGS,
                      topics=("aum",))
    assert result.status == "not_found"


def test_statement_chunks_stay_on_one_source():
    result = retrieve("How do I download my capital gains statement?",
                      "general", STORE, SETTINGS)
    assert result.status == "ok"
    assert all(c.scheme_id == "general" for c in result.chunks)
    assert len({c.source_id for c in result.chunks}) == 1
    assert result.chunks[0].topic == "capital_gains_statement"


def test_weak_match_without_topic_is_not_found():
    similarities = {c.chunk_id: 0.2 for c in STORE.snapshot.chunks}
    store = MemoryStore(STORE.snapshot.chunks, similarities=similarities)
    result = retrieve("What about HDFC Mid Cap Fund?", "mid-cap", store, SETTINGS, topics=())
    assert result.status == "not_found"


def test_charges_retrieve_expense_ratio_and_exit_load():
    result = retrieve("What are the charges for HDFC Mid Cap Fund?",
                      "mid-cap", STORE, SETTINGS)
    topics = {chunk.topic for chunk in result.chunks}
    assert result.status == "ok"
    assert {"expense_ratio", "exit_load"} <= topics


def test_minimum_investment_retrieves_both_minimums():
    result = retrieve("What is the minimum investment for HDFC Large Cap Fund?",
                      "large-cap", STORE, SETTINGS)
    topics = {chunk.topic for chunk in result.chunks}
    assert {"min_sip", "min_lumpsum"} <= topics


def test_statement_charge_uses_info_chunk():
    result = retrieve("Is there a charge for the account statement?",
                      "general", STORE, SETTINGS)
    assert result.status == "ok"
    assert result.chunks[0].topic == "account_statement_info"


def test_whatsapp_statement_topic():
    result = retrieve("How do I download my account statement on WhatsApp?",
                      "general", STORE, SETTINGS)
    assert result.status == "ok"
    assert result.chunks[0].topic == "account_statement_whatsapp"


def test_nav_question_is_not_found():
    result = retrieve("What is today's NAV of HDFC Flexi Cap Fund?",
                      "flexi-cap", STORE, SETTINGS, topics=())
    assert result.status == "not_found"


def test_gold_sip_returns_availability_chunk():
    result = retrieve("What is the minimum SIP for HDFC Gold ETF Fund of Fund?",
                      "gold-fof", STORE, SETTINGS)
    assert result.chunks[0].chunk_id == "gold-fof:min_sip"
    assert "not allowed" in result.chunks[0].fallback_answer


def test_detect_topics_for_seven_problem_topics():
    assert "expense_ratio" in detect_topics("What is the expense ratio of HDFC Mid Cap Fund?")
    assert "exit_load" in detect_topics("What is the exit load on HDFC Small Cap Fund?")
    assert "min_sip" in detect_topics("What is the minimum SIP for HDFC Large Cap Fund?")
    assert "lock_in" in detect_topics("What is the lock-in period for HDFC ELSS Tax Saver Fund?")
    assert "riskometer" in detect_topics("What is the riskometer level of HDFC Defence Fund?")
    assert "benchmark" in detect_topics("Which index is the benchmark for HDFC Multi Cap Fund?")
    assert "capital_gains_statement" in detect_topics("How do I download my capital gains statement?")
