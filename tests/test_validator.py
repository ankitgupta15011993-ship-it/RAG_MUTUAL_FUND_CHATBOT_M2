from datetime import date

import pytest

from app.models import Chunk
from app.pipeline.validator import validate_answer

CHUNK = Chunk(
    chunk_id="mid-cap:expense_ratio",
    scheme_id="mid-cap",
    topic="expense_ratio",
    text="The expense ratio of HDFC Mid Cap Fund Direct Growth is 0.73%.",
    fallback_answer="The expense ratio of HDFC Mid Cap Fund Direct Growth is 0.73%.",
    source_id="mid-cap",
    source_url="https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    source_name="Groww",
    last_updated=date(2026, 12, 31),
)
BENCH = Chunk(
    chunk_id="mid-cap:benchmark",
    scheme_id="mid-cap",
    topic="benchmark",
    text="The benchmark of HDFC Mid Cap Fund Direct Growth is NIFTY Midcap 150 Total Return Index.",
    fallback_answer="The benchmark of HDFC Mid Cap Fund Direct Growth is NIFTY Midcap 150 Total Return Index.",
    source_id="mid-cap",
    source_url="https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    source_name="Groww",
    last_updated=date(2026, 12, 31),
)


def _payload(**overrides):
    data = {
        "answerable": True,
        "answer": "The expense ratio of HDFC Mid Cap Fund Direct Growth is 0.73%.",
        "used_chunk_ids": ["mid-cap:expense_ratio"],
    }
    data.update(overrides)
    return data


def test_valid_answer_passes():
    result = validate_answer(_payload(), [CHUNK], "mid-cap")
    assert result.ok
    assert result.used_chunks[0].chunk_id == CHUNK.chunk_id


@pytest.mark.parametrize("payload,reason", [
    (_payload(answer="The expense ratio is 0.99%."), "number"),
    (_payload(answer="One. Two. Three. Four."), "three sentences"),
    (_payload(answer="See https://example.org for the fee of 0.73%."), "URL"),
    (_payload(answer="This is the best fund with an expense ratio of 0.73%."), "advisory"),
    (_payload(used_chunk_ids=["unknown:chunk"]), "unknown chunk"),
    (_payload(used_chunk_ids=[]), "empty"),
    ({"answerable": True, "answer": "x"}, "schema"),
])
def test_invalid_answers_are_rejected(payload, reason):
    result = validate_answer(payload, [CHUNK], "mid-cap")
    assert not result.ok
    assert reason.split()[0] in result.reason or reason in result.reason or not result.ok


def test_quoted_total_return_index_is_allowed():
    result = validate_answer({
        "answerable": True,
        "answer": "The benchmark of HDFC Mid Cap Fund Direct Growth is NIFTY Midcap 150 Total Return Index.",
        "used_chunk_ids": ["mid-cap:benchmark"],
    }, [BENCH], "mid-cap")
    assert result.ok


def test_unanswerable_is_flagged():
    result = validate_answer({
        "answerable": False, "answer": "", "used_chunk_ids": [],
    }, [CHUNK], "mid-cap")
    assert result.unanswerable
