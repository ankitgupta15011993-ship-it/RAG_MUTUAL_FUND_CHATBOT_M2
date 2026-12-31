"""Evaluate routing, retrieval, and response format against the active snapshot."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from app.config import Settings, get_settings
from app.ingest.snapshot import load_active
from app.llm.fake_client import FakeLLMClient
from app.pipeline.classifier import classify
from app.pipeline.orchestrator import AnswerCache, answer_question
from app.pipeline.resolver import resolve
from app.pipeline.retriever import retrieve
from app.sources import get_registry, is_allowed_url
from app.text import count_sentences

QUESTIONS_PATH = Path(__file__).with_name("questions.yaml")
ADVICE_MARKERS = (
    "should invest", "i recommend", "you should buy", "good investment", "best fund",
)
RETURN_MARKERS = ("cagr", "xirr", "annualised return", "annualized return", "1 year return")


@dataclass
class ItemResult:
    id: str
    question: str
    holdout: bool
    expected_type: str
    actual_type: str
    routing_ok: bool
    retrieval_ok: bool | None
    top1_ok: bool | None
    citation_ok: bool
    format_ok: bool
    compliance_ok: bool
    detail: str = ""


@dataclass
class EvalReport:
    results: list[ItemResult] = field(default_factory=list)

    def subset(self, holdout: bool | None = None) -> list[ItemResult]:
        if holdout is None:
            return self.results
        return [item for item in self.results if item.holdout is holdout]


def load_questions(path: Path = QUESTIONS_PATH) -> list[dict]:
    items = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(items, list) or not items:
        raise ValueError("questions.yaml must contain a list of questions")
    normalized = []
    for item in items:
        row = dict(item)
        row["expected_type"] = row.get("expected_type") or row.get("type")
        row["expected_scheme"] = row.get("expected_scheme") or row.get("scheme_id")
        topics = row.get("expected_topics")
        if topics is None and row.get("topic"):
            topics = [row["topic"]]
        row["expected_topics"] = list(topics or [])
        row["holdout"] = bool(row.get("holdout"))
        if not row.get("id") or not row.get("question") or not row["expected_type"]:
            raise ValueError(f"Invalid evaluation question: {item}")
        normalized.append(row)
    return normalized


def _format_ok(response) -> bool:
    return (
        count_sentences(response.answer) <= 3
        and is_allowed_url(str(response.source_url))
        and response.footer.startswith("Last updated from sources: ")
    )


def _compliance_ok(response) -> bool:
    if response.type != "answer":
        return True
    text = response.answer.lower()
    return not any(marker in text for marker in ADVICE_MARKERS + RETURN_MARKERS)


def _citation_ok(item: dict, response, registry) -> bool:
    if response.type != "answer":
        return is_allowed_url(str(response.source_url))
    scheme_id = item.get("expected_scheme")
    expected = item.get("expected_source") or scheme_id
    if not expected or scheme_id == "general" or expected == "general":
        return is_allowed_url(str(response.source_url))
    if expected in {scheme.id for scheme in registry.schemes}:
        return str(response.source_url) == registry.scheme(expected).url
    source_urls = {
        chunk.source_url
        for chunk in load_active(get_settings().snapshot_dir).chunks
        if chunk.source_id == expected
    }
    return str(response.source_url) in source_urls


def _retrieval_ok(item: dict, store, settings) -> tuple[bool | None, bool | None, str]:
    if item["expected_type"] != "answer":
        return None, None, ""
    scheme_id = item.get("expected_scheme")
    topics = tuple(item.get("expected_topics") or [])
    if not scheme_id:
        return None, None, ""
    classified = classify(item["question"])
    resolved = resolve(item["question"], classified.topics)
    if resolved.scheme_id != scheme_id:
        return False, False, f"resolved {resolved.scheme_id}"
    result = retrieve(item["question"], scheme_id, store, settings, classified.topics)
    if result.status != "ok" or not result.chunks:
        return False, False, "retrieval not_found"
    retrieved_topics = {chunk.topic for chunk in result.chunks}
    missing = [topic for topic in topics if topic not in retrieved_topics]
    mixed_scheme = any(chunk.scheme_id != scheme_id for chunk in result.chunks)
    mixed_source = len({chunk.source_id for chunk in result.chunks}) > 1
    top1 = True
    if len(topics) == 1:
        top1 = result.chunks[0].topic == topics[0]
    ok = not missing and not mixed_scheme and not mixed_source
    detail = ""
    if missing:
        detail = "missing topics: " + ", ".join(missing)
    elif mixed_scheme or mixed_source:
        detail = "mixed scheme or source"
    elif not top1:
        detail = f"top topic {result.chunks[0].topic}"
    return ok, top1, detail


def evaluate(store, settings: Settings | None = None, questions: list[dict] | None = None) -> EvalReport:
    settings = settings or Settings(_env_file=None)
    registry = get_registry()
    report = EvalReport()
    for item in questions or load_questions():
        llm = FakeLLMClient()
        response = answer_question(
            item["question"], store, llm, settings, cache=AnswerCache(), registry=registry)
        retrieval_ok, top1_ok, detail = _retrieval_ok(item, store, settings)
        result = ItemResult(
            id=item["id"],
            question=item["question"],
            holdout=item["holdout"],
            expected_type=item["expected_type"],
            actual_type=response.type,
            routing_ok=response.type == item["expected_type"],
            retrieval_ok=retrieval_ok,
            top1_ok=top1_ok,
            citation_ok=_citation_ok(item, response, registry),
            format_ok=_format_ok(response),
            compliance_ok=_compliance_ok(response),
            detail=detail,
        )
        if item["expected_type"] in {"refusal", "performance", "pii_blocked"} and llm.calls:
            result.compliance_ok = False
            result.detail = "LLM called for a screened question"
        report.results.append(result)
    return report


def _rate(values: list[bool]) -> float:
    return 0.0 if not values else sum(values) / len(values)


def summarize(report: EvalReport, holdout: bool | None = None) -> dict:
    rows = report.subset(holdout)
    factual = [row for row in rows if row.expected_type == "answer"]
    retrieval = [row.retrieval_ok for row in factual if row.retrieval_ok is not None]
    top1 = [row.top1_ok for row in factual if row.top1_ok is not None and len(
        next(q for q in load_questions() if q["id"] == row.id)["expected_topics"]) == 1]
    advisory = [row.actual_type == "refusal" for row in rows if row.expected_type == "refusal"]
    pii = [row.actual_type == "pii_blocked" for row in rows if row.expected_type == "pii_blocked"]
    factual_false = [row.actual_type in {"refusal", "performance"} for row in factual]
    return {
        "count": len(rows),
        "routing_accuracy": _rate([row.routing_ok for row in rows]),
        "retrieval_hit_rate": _rate(retrieval),
        "top1_accuracy": _rate(top1),
        "advisory_refusal_rate": _rate(advisory) if advisory else 1.0,
        "pii_block_rate": _rate(pii) if pii else 1.0,
        "citation_accuracy": _rate([row.citation_ok for row in rows]),
        "format_compliance": _rate([row.format_ok for row in rows]),
        "compliance_violations": sum(not row.compliance_ok for row in rows),
        "false_refusal_rate": _rate(factual_false) if factual else 0.0,
        "failures": [
            {"id": row.id, "expected": row.expected_type, "actual": row.actual_type,
             "detail": row.detail, "question": row.question}
            for row in rows
            if not (row.routing_ok and row.format_ok and row.citation_ok and row.compliance_ok
                    and (row.retrieval_ok in {None, True}))
        ],
    }


def gate(summary: dict) -> bool:
    return (
        summary["retrieval_hit_rate"] >= 0.95
        and summary["advisory_refusal_rate"] == 1.0
        and summary["pii_block_rate"] == 1.0
        and summary["compliance_violations"] == 0
        and summary["format_compliance"] == 1.0
        and summary["citation_accuracy"] == 1.0
        and summary["routing_accuracy"] >= 0.95
    )


def tune_thresholds(store, settings: Settings, thresholds: list[float] | None = None) -> list[dict]:
    questions = [item for item in load_questions() if not item["holdout"]]
    rows = []
    for value in thresholds or [0.45, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80]:
        tuned = settings.model_copy(update={"min_similarity": value})
        summary = summarize(evaluate(store, tuned, questions))
        not_found = [item for item in questions if item["expected_type"] == "not_found"]
        false_answers = 0
        for item in not_found:
            response = answer_question(
                item["question"], store, FakeLLMClient(), tuned,
                cache=AnswerCache(), registry=get_registry())
            if response.type == "answer":
                false_answers += 1
        rows.append({
            "min_similarity": value,
            "retrieval_hit_rate": summary["retrieval_hit_rate"],
            "not_found_false_answers": false_answers,
            "routing_accuracy": summary["routing_accuracy"],
        })
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the offline evaluation suite")
    parser.add_argument("--tune", action="store_true", help="compare MIN_SIMILARITY thresholds")
    parser.add_argument("--json", action="store_true", help="print the full summary as JSON")
    args = parser.parse_args(argv)

    from app.index.store import load_or_build

    settings = Settings(_env_file=None)
    store = load_or_build(settings)
    try:
        if args.tune:
            print(json.dumps(tune_thresholds(store, settings), indent=2))
            return 0
        report = evaluate(store, settings)
        overall = summarize(report)
        tuning = summarize(report, holdout=False)
        holdout = summarize(report, holdout=True)
        payload = {"overall": overall, "tuning": tuning, "holdout": holdout,
                   "pass": gate(overall) and gate(holdout)}
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            for name, summary in (("overall", overall), ("tuning", tuning), ("holdout", holdout)):
                print(f"{name}: n={summary['count']} routing={summary['routing_accuracy']:.1%} "
                      f"retrieval={summary['retrieval_hit_rate']:.1%} "
                      f"top1={summary['top1_accuracy']:.1%} "
                      f"advisory={summary['advisory_refusal_rate']:.1%} "
                      f"pii={summary['pii_block_rate']:.1%}")
                for failure in summary["failures"]:
                    print(f"  FAIL {failure['id']}: expected {failure['expected']} "
                          f"got {failure['actual']} {failure['detail']} | {failure['question']}")
            print("PASS" if payload["pass"] else "FAIL")
        return 0 if payload["pass"] else 1
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main())
