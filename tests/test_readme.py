from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_readme_has_required_handover_sections():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Facts-only. No investment advice." in text
    assert "HDFC Mutual Fund" in text
    for name in (
        "HDFC Mid Cap Fund",
        "HDFC Small Cap Fund",
        "HDFC Large Cap Fund",
        "HDFC Silver ETF FoF",
        "HDFC Multi Cap Fund",
        "HDFC Pharma and Healthcare Fund",
        "HDFC Flexi Cap Fund",
        "HDFC Defence Fund",
        "HDFC Innovation Fund",
        "HDFC NIFTY 50 Index Fund",
        "HDFC Gold ETF Fund of Fund",
        "HDFC BSE Sensex Index Fund",
        "HDFC ELSS Tax Saver Fund",
    ):
        assert name in text
    lowered = text.lower()
    assert "setup" in lowered
    assert "architecture" in lowered
    assert "limitation" in lowered
