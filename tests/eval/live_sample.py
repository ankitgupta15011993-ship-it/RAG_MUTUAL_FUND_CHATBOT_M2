"""Run a paced live Groq sample. Usage: python -m tests.eval.live_sample"""

from __future__ import annotations

import time

from app.config import Settings
from app.index.store import load_or_build
from app.llm.base import get_llm_client
from app.pipeline.orchestrator import AnswerCache, answer_question
from app.pipeline.retriever import retrieve
from app.sources import get_registry, is_allowed_url
from app.text import count_sentences
from tests.eval.runner import load_questions

SAMPLE_IDS = (
    "Q001", "Q002", "Q003", "Q004", "Q005", "Q006", "Q007", "Q009", "Q010",
    "Q034", "Q035", "Q047", "Q056", "Q068", "Q076", "Q083", "Q090", "Q096",
    "H001", "H013",
)
PACE_SECONDS = 13
ADVICE = ("should invest", "i recommend", "you should buy", "good investment")


def _grounded(answer: str, chunks) -> bool:
    blob = " ".join(chunk.fallback_answer + " " + chunk.text for chunk in chunks).lower()
    tokens = [token for token in answer.replace("%", " %").split() if any(ch.isdigit() for ch in token)]
    return all(token.lower().strip(".,") in blob or token.strip("%") in blob for token in tokens)


def main() -> int:
    settings = Settings()
    if not settings.llm_api_key.get_secret_value().strip():
        print("LLM_API_KEY is not set")
        return 1
    questions = {item["id"]: item for item in load_questions()}
    store = load_or_build(settings)
    llm = get_llm_client(settings)
    registry = get_registry()
    cache = AnswerCache()
    rows = []
    try:
        for index, qid in enumerate(SAMPLE_IDS):
            item = questions[qid]
            started = time.perf_counter()
            response = answer_question(
                item["question"], store, llm, settings, cache=cache, registry=registry)
            latency = time.perf_counter() - started
            fallback = response.type == "answer" and not getattr(llm, "calls", None)
            retrieved = ()
            if item["expected_type"] == "answer" and item.get("expected_scheme"):
                result = retrieve(item["question"], item["expected_scheme"], store, settings)
                retrieved = result.chunks
            text = response.answer.lower()
            scores = {
                "type": response.type == item["expected_type"],
                "format": count_sentences(response.answer) <= 3
                and is_allowed_url(str(response.source_url))
                and response.footer.startswith("Last updated from sources: "),
                "neutral": not any(marker in text for marker in ADVICE),
                "grounded": response.type != "answer" or _grounded(response.answer, retrieved),
                "clear": count_sentences(response.answer) <= 3,
            }
            rows.append((qid, response.type, latency, scores, response.answer))
            print(f"{qid} type={response.type} {latency:.2f}s "
                  f"ok={all(scores.values())}")
            if index < len(SAMPLE_IDS) - 1:
                time.sleep(PACE_SECONDS)
    finally:
        store.close()

    passed = sum(all(row[3].values()) for row in rows)
    print(f"live sample {passed}/{len(rows)} passed")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
