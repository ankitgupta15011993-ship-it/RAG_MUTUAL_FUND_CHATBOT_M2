import os

import pytest

from app.config import Settings
from app.llm.base import ANSWER_SCHEMA, load_system_prompt
from app.llm.groq_client import GroqClient
from app.pipeline.orchestrator import build_user_prompt
from tests.helpers import chunk_map

pytestmark = pytest.mark.live


def _live_enabled() -> bool:
    return os.environ.get("RUN_LIVE_GROQ") == "1"


@pytest.mark.skipif(not _live_enabled(), reason="live Groq tests run only when requested")
def test_live_groq_structured_answer():
    settings = Settings()
    if not settings.llm_api_key.get_secret_value().strip():
        pytest.skip("LLM_API_KEY is not set")
    chunk = chunk_map()["mid-cap:expense_ratio"]
    client = GroqClient(settings)
    payload = client.complete_json(
        load_system_prompt(),
        build_user_prompt("What is the expense ratio of HDFC Mid Cap Fund?", [chunk]),
        ANSWER_SCHEMA,
    )
    assert payload["answerable"] is True
    assert "0.73" in payload["answer"]
    assert chunk.chunk_id in payload["used_chunk_ids"]
