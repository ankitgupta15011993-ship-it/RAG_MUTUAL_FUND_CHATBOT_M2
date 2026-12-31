import json
from types import SimpleNamespace

import httpx
import pytest
from groq import APITimeoutError, AuthenticationError, InternalServerError, RateLimitError

from app.config import Settings
from app.llm.base import ANSWER_SCHEMA, LLMUnavailableError, get_llm_client, load_system_prompt
from app.llm.fake_client import FakeLLMClient
from app.llm.groq_client import GroqClient
from app.llm.quota import Quota, estimate_tokens


class FakeClock:
    def __init__(self):
        self.now = 1_704_067_200.0

    def __call__(self):
        return self.now


class StubResponse:
    def __init__(self, payload, finish_reason="stop", headers=None, status_code=200):
        self._payload = payload
        self.headers = headers or {
            "x-ratelimit-remaining-requests": "90",
            "x-ratelimit-remaining-tokens": "7000",
        }
        self.status_code = status_code
        self._finish_reason = finish_reason

    def parse(self):
        return SimpleNamespace(
            choices=[SimpleNamespace(
                finish_reason=self._finish_reason,
                message=SimpleNamespace(content=json.dumps(self._payload)
                                        if isinstance(self._payload, dict) else self._payload),
            )],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40),
        )


class StubCompletions:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = []
        self.with_raw_response = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.result


class StubGroq:
    def __init__(self, completions):
        self.chat = SimpleNamespace(completions=completions)


def _settings(**overrides):
    values = dict(_env_file=None, llm_api_key="test-key")
    values.update(overrides)
    return Settings(**values)


def test_prompt_stays_near_token_budget():
    prompt = load_system_prompt()
    sample_user = "<context>\n" + "\n".join(
        f"[mid-cap:expense_ratio] The expense ratio is 0.73%." for _ in range(4)
    ) + "\n</context>\n<question>\nWhat is the expense ratio?\n</question>"
    assert estimate_tokens(prompt) + estimate_tokens(sample_user) < 600
    assert "used_chunk_ids" in prompt


def test_no_api_key_returns_unavailable_client():
    client = get_llm_client(Settings(_env_file=None, llm_api_key=""))
    with pytest.raises(LLMUnavailableError) as exc:
        client.complete_json("s", "u", ANSWER_SCHEMA)
    assert exc.value.reason == "missing_api_key"


def test_fake_client_records_calls_and_scripts():
    fake = FakeLLMClient(script=[{"answerable": True, "answer": "Ok.", "used_chunk_ids": ["a"]}])
    assert fake.complete_json("s", "u", ANSWER_SCHEMA)["answer"] == "Ok."
    assert len(fake.calls) == 1


def test_groq_client_sends_architecture_settings():
    payload = {"answerable": True, "answer": "The expense ratio is 0.73%.",
               "used_chunk_ids": ["mid-cap:expense_ratio"]}
    completions = StubCompletions(StubResponse(payload))
    client = GroqClient(_settings(), quota=Quota.from_settings(_settings(), clock=FakeClock()),
                        client=StubGroq(completions))
    result = client.complete_json("system", "user", ANSWER_SCHEMA)
    assert result["answerable"] is True
    sent = completions.calls[0]
    assert sent["model"] == "openai/gpt-oss-120b"
    assert sent["max_completion_tokens"] == 700
    assert sent["reasoning_effort"] == "low"
    assert sent["include_reasoning"] is False
    assert sent["temperature"] == 0.5
    assert sent["stream"] is False
    assert sent["response_format"]["json_schema"]["strict"] is True


def _client_raising(error):
    completions = StubCompletions(error=error)
    settings = _settings()
    return GroqClient(settings, quota=Quota.from_settings(settings, clock=FakeClock()),
                      client=StubGroq(completions)), completions


def _http_response(status, headers=None):
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    return httpx.Response(status, headers=headers or {}, request=request)


def test_rate_limit_pauses_and_raises():
    error = RateLimitError("limited", response=_http_response(429, {"retry-after": "7"}),
                           body=None)
    client, _ = _client_raising(error)
    with pytest.raises(LLMUnavailableError) as exc:
        client.complete_json("s", "u", ANSWER_SCHEMA)
    assert exc.value.reason == "rate_limited"
    assert not client.quota.can_reserve(10)


def test_auth_error_disables_client():
    error = AuthenticationError("nope", response=_http_response(401), body=None)
    client, _ = _client_raising(error)
    with pytest.raises(LLMUnavailableError) as exc:
        client.complete_json("s", "u", ANSWER_SCHEMA)
    assert exc.value.reason == "auth"
    assert client.quota.blocked


def test_server_error_raises_unavailable():
    error = InternalServerError("boom", response=_http_response(500), body=None)
    client, _ = _client_raising(error)
    with pytest.raises(LLMUnavailableError) as exc:
        client.complete_json("s", "u", ANSWER_SCHEMA)
    assert exc.value.reason == "unavailable"


def test_timeout_raises_unavailable():
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    client, _ = _client_raising(APITimeoutError(request=request))
    with pytest.raises(LLMUnavailableError) as exc:
        client.complete_json("s", "u", ANSWER_SCHEMA)
    assert exc.value.reason == "timeout"


def test_truncated_and_invalid_json():
    settings = _settings()
    truncated = GroqClient(settings, quota=Quota.from_settings(settings, clock=FakeClock()),
                           client=StubGroq(StubCompletions(StubResponse({}, finish_reason="length"))))
    with pytest.raises(LLMUnavailableError) as exc:
        truncated.complete_json("s", "u", ANSWER_SCHEMA)
    assert exc.value.reason == "truncated"

    invalid = GroqClient(settings, quota=Quota.from_settings(settings, clock=FakeClock()),
                         client=StubGroq(StubCompletions(StubResponse("not-json"))))
    with pytest.raises(LLMUnavailableError) as exc:
        invalid.complete_json("s", "u", ANSWER_SCHEMA)
    assert exc.value.reason == "invalid_json"


def test_quota_exhaustion_skips_sdk_call():
    settings = _settings()
    quota = Quota.from_settings(settings, clock=FakeClock())
    quota.disable()
    completions = StubCompletions(StubResponse({}))
    client = GroqClient(settings, quota=quota, client=StubGroq(completions))
    with pytest.raises(LLMUnavailableError) as exc:
        client.complete_json("s", "u", ANSWER_SCHEMA)
    assert exc.value.reason == "quota"
    assert completions.calls == []
