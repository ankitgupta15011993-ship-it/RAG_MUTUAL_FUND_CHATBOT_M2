from pathlib import Path

import pytest
import yaml

from app.pipeline.pii import has_pii

CASES = yaml.safe_load(
    (Path(__file__).parent / "fixtures" / "pii_cases.yaml").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("text", CASES["blocked"])
def test_pii_is_blocked(text):
    assert has_pii(text)


@pytest.mark.parametrize("text", CASES["allowed"])
def test_pii_is_allowed(text):
    assert not has_pii(text)


def test_shared_fixture_covers_exit_examples():
    allowed = " ".join(CASES["allowed"]).lower()
    assert "nifty 50" in allowed
    assert "₹5000" in " ".join(CASES["allowed"]) or "5000" in allowed
    assert "using pan" in allowed
    blocked = " ".join(CASES["blocked"]).lower()
    for marker in ("pan", "aadhaar", "98765", "@", "folio", "otp"):
        assert marker in blocked
