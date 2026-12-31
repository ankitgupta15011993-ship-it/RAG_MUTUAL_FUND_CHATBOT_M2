import logging

import pytest
from fastapi.testclient import TestClient

from app.api.limits import IpRateLimiter
from app.config import Settings
from app.llm.fake_client import FakeLLMClient
from app.main import create_app
from app.pipeline.formatter import ui_text
from app.sources import get_registry, is_allowed_url
from app.text import count_sentences
from tests.helpers import MemoryStore

SETTINGS = Settings(_env_file=None)
REGISTRY = get_registry()
STORE = MemoryStore()


def make_client(llm=None, store=STORE, limiter=None, load_index=False):
    app = create_app(
        store=store,
        llm=llm or FakeLLMClient(),
        settings=SETTINGS,
        load_index=load_index,
        limiter=limiter or IpRateLimiter(6, 50),
    )
    return TestClient(app)


@pytest.fixture
def client():
    with make_client() as test_client:
        yield test_client


def _assert_ask(payload):
    assert payload["type"] in {
        "answer", "refusal", "performance", "pii_blocked",
        "clarification", "out_of_scope", "not_found",
    }
    assert count_sentences(payload["answer"]) <= 3
    assert is_allowed_url(payload["source_url"])
    assert payload["footer"].startswith("Last updated from sources: ")
    assert payload["source_name"]
    assert payload["last_updated"]


def test_health_reports_snapshot_without_llm(client):
    llm = FakeLLMClient()
    with make_client(llm=llm) as local:
        response = local.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["snapshot_id"]
    assert llm.calls == []


def test_health_503_when_index_missing():
    with make_client(store=None) as local:
        response = local.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "Service unavailable."}


def test_config_returns_ui_copy_schemes_and_pii_response(client):
    response = client.get("/api/v1/config")
    assert response.status_code == 200
    payload = response.json()
    ui = ui_text()
    assert payload["welcome"] == ui["welcome"]
    assert payload["disclaimer"] == "Facts-only. No investment advice."
    assert payload["examples"] == ui["examples"]
    assert len(payload["schemes"]) == 13
    assert payload["pii_blocked"]["type"] == "pii_blocked"
    _assert_ask(payload["pii_blocked"])


@pytest.mark.parametrize("question,expected", [
    ("What is the expense ratio of HDFC Mid Cap Fund?", "answer"),
    ("Should I invest in this fund?", "refusal"),
    ("What returns has HDFC Mid Cap Fund given?", "performance"),
    ("My PAN is ABCDE1234F, what is the exit load?", "pii_blocked"),
    ("What is the exit load?", "clarification"),
    ("What is the expense ratio of SBI Small Cap Fund?", "out_of_scope"),
    ("What is the weather today?", "out_of_scope"),
])
def test_ask_covers_response_types(client, question, expected):
    response = client.post("/api/v1/ask", json={"question": question})
    assert response.status_code == 200
    payload = response.json()
    _assert_ask(payload)
    assert payload["type"] == expected


def test_not_found_for_missing_topic_without_chunk():
    store = MemoryStore([c for c in STORE.snapshot.chunks if c.topic != "aum"])
    with make_client(store=store) as local:
        response = local.post("/api/v1/ask", json={"question": "What is the AUM of HDFC Mid Cap Fund?"})
    assert response.status_code == 200
    assert response.json()["type"] == "not_found"


@pytest.mark.parametrize("body", [
    {},
    {"question": ""},
    {"question": "   "},
    {"question": "x" * 301},
    {"question": 12},
    "not-json",
])
def test_invalid_ask_never_echoes_input(client, body):
        if body == "not-json":
            leaked = "UNIQUE_MALFORMED_QUESTION_TEXT"
            response = client.post(
                "/api/v1/ask",
                content=b'{"question": "' + leaked.encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        else:
            response = client.post("/api/v1/ask", json=body)
            leaked = str(body.get("question", "")) if isinstance(body, dict) else ""
        assert response.status_code == 422
        assert response.json() == {"detail": "Please enter a valid question."}
        if leaked:
            assert leaked not in response.text


def test_oversized_body_is_rejected(client):
    blob = "x" * 5000
    response = client.post(
        "/api/v1/ask",
        content=blob.encode("utf-8"),
        headers={"Content-Type": "application/json", "Content-Length": str(len(blob))},
    )
    assert response.status_code == 413
    assert blob not in response.text


def test_rate_limit_on_ask_but_not_health():
    limiter = IpRateLimiter(per_minute=2, per_day=50)
    with make_client(limiter=limiter) as local:
        first = local.post("/api/v1/ask", json={"question": "Should I invest in this fund?"})
        second = local.post("/api/v1/ask", json={"question": "Which fund is better?"})
        third = local.post("/api/v1/ask", json={"question": "Should I invest in this fund?"})
        health = local.get("/api/v1/health")
    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
    assert third.json() == {"detail": "Please retry shortly."}
    assert "Should I invest" not in third.text
    assert health.status_code == 200


def test_forwarded_ip_is_used_for_rate_limit():
    limiter = IpRateLimiter(per_minute=1, per_day=50)
    with make_client(limiter=limiter) as local:
        headers_a = {"X-Forwarded-For": "203.0.113.10, 10.0.0.1"}
        headers_b = {"X-Forwarded-For": "203.0.113.11"}
        first = local.post("/api/v1/ask", json={"question": "Should I invest in this fund?"}, headers=headers_a)
        second = local.post("/api/v1/ask", json={"question": "Should I invest in this fund?"}, headers=headers_a)
        other = local.post("/api/v1/ask", json={"question": "Should I invest in this fund?"}, headers=headers_b)
    assert first.status_code == 200
    assert second.status_code == 429
    assert other.status_code == 200


def test_ask_503_when_index_missing():
    with make_client(store=None) as local:
        response = local.post("/api/v1/ask", json={"question": "What is the expense ratio of HDFC Mid Cap Fund?"})
    assert response.status_code == 503
    assert "expense ratio" not in response.text.lower()


def test_security_headers_and_ui(client):
    page = client.get("/")
    ask = client.post("/api/v1/ask", json={"question": "Should I invest in this fund?"})
    for response in (page, ask):
        assert "default-src 'self'" in response.headers["content-security-policy"]
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["x-request-id"]
    assert page.status_code == 200
    assert "Facts-only. No investment advice." in page.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/pii.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200


def test_logs_and_errors_omit_question_text(client, caplog):
    question = "What is the expense ratio of HDFC Mid Cap Fund?"
    with caplog.at_level(logging.INFO):
        ok = client.post("/api/v1/ask", json={"question": question})
        bad = client.post("/api/v1/ask", json={"question": "PAN ABCDE1234F " + question})
    assert ok.status_code == 200
    assert bad.status_code == 200
    joined = "\n".join(record.getMessage() for record in caplog.records)
    assert question not in joined
    assert "ABCDE1234F" not in joined
    assert "detail" not in ok.json()
