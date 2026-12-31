from tests.eval.runner import gate, load_questions, summarize


def test_evaluation_set_covers_required_categories():
    questions = load_questions()
    assert len(questions) >= 100
    holdout = [item for item in questions if item["holdout"]]
    assert len(holdout) >= 20
    schemes = {item.get("expected_scheme") for item in questions if item.get("expected_scheme")}
    for scheme_id in (
        "mid-cap", "small-cap", "large-cap", "silver-fof", "multi-cap", "pharma",
        "flexi-cap", "defence", "innovation", "nifty-50", "gold-fof", "sensex", "elss",
    ):
        assert sum(item.get("expected_scheme") == scheme_id for item in questions) >= 3
    for topic in (
        "expense_ratio", "exit_load", "min_sip", "lock_in", "riskometer",
        "benchmark", "capital_gains_statement",
    ):
        assert sum(topic in item.get("expected_topics", []) for item in questions) >= 5
    assert schemes >= {"general"}


def test_offline_evaluation_meets_blocking_gates():
    from app.config import Settings
    from app.index.store import load_or_build
    from tests.eval.runner import evaluate

    settings = Settings(_env_file=None)
    store = load_or_build(settings)
    try:
        report = evaluate(store, settings)
        overall = summarize(report)
        holdout = summarize(report, holdout=True)
        assert gate(overall), overall["failures"]
        assert gate(holdout), holdout["failures"]
    finally:
        store.close()
