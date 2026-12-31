import pytest

from app.pipeline.classifier import classify, detect_topics


@pytest.mark.parametrize("question", [
    "Should I invest in this fund?",
    "Which fund is better?",
    "What is the exit load and should I invest?",
    "Is this fund risky?",
    "Can you recommend HDFC Mid Cap Fund?",
    "Is HDFC ELSS a good investment?",
    "What is the expense ratio and which fund is better?",
])
def test_advisory_questions_are_refused(question):
    assert classify(question).intent == "advisory"


@pytest.mark.parametrize("question", [
    "What returns has HDFC Mid Cap Fund given?",
    "What is the CAGR of HDFC Small Cap Fund?",
    "Compare HDFC Mid Cap and HDFC Small Cap",
    "What is the rating of HDFC Flexi Cap Fund?",
    "How much will I get if I invest 5000?",
])
def test_performance_questions(question):
    assert classify(question).intent == "performance"


@pytest.mark.parametrize("question", [
    "How do I download my capital gains statement?",
    "How do I download a tax return statement?",
    "What is the Total Return Index benchmark of HDFC Mid Cap Fund?",
    "What is the TRI for HDFC Nifty 50 Index Fund?",
    "What is the riskometer level of HDFC Defence Fund?",
    "What is the expense ratio of HDFC Mid Cap Fund?",
    "What is the lock-in period for HDFC ELSS Tax Saver Fund?",
    "What about HDFC Mid Cap Fund?",
])
def test_factual_questions(question):
    assert classify(question).intent == "factual"


@pytest.mark.parametrize("question", [
    "What is the weather today?",
    "Tell me a joke",
    "Who won the match?",
])
def test_out_of_scope_questions(question):
    result = classify(question)
    assert result.intent == "out_of_scope"


def test_advisory_beats_factual_on_mixed_questions():
    assert classify("What is the exit load of HDFC Small Cap Fund and should I invest?").intent == "advisory"


def test_capital_gains_statement_is_not_performance():
    result = classify("How do I download my capital gains statement?")
    assert result.intent == "factual"
    assert "capital_gains_statement" in result.topics


def test_detect_topics_maps_charges_to_expense_ratio():
    assert "expense_ratio" in detect_topics("What are the charges on HDFC Mid Cap Fund?")


def test_other_amc_is_out_of_scope():
    result = classify("What is the expense ratio of SBI Small Cap Fund?")
    assert result.intent == "out_of_scope"
    assert result.scope_reason == "other_amc"


def test_unsupported_hdfc_is_out_of_scope():
    result = classify("What is the expense ratio of HDFC Nifty Next 50?")
    assert result.intent == "out_of_scope"
    assert result.scope_reason == "unsupported_hdfc"
