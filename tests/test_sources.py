import re
import shutil

import pytest

from app.config import CONFIG_DIR, ROOT_DIR
from app.sources import is_allowed_url, load_registry

registry = load_registry()


def test_registry_matches_problem_statement():
    text = (ROOT_DIR / "docs" / "ProblemStatement.txt").read_text(encoding="utf-8")
    expected = re.findall(r"https://groww\.in/\S+", text)
    assert len(expected) == 13
    assert [s.url for s in registry.schemes] == expected
    assert len({s.id for s in registry.schemes}) == 13


def test_factsheet_mapping():
    passive = {s.id for s in registry.schemes if s.factsheet == "index_solutions"}
    assert passive == {"nifty-50", "sensex", "gold-fof", "silver-fof"}


def test_scheme_lookup():
    assert registry.scheme("elss").name == "HDFC ELSS Tax Saver Fund"
    with pytest.raises(KeyError):
        registry.scheme("unknown")


@pytest.mark.parametrize("url", [
    "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    "https://www.hdfcfund.com",
    "https://hdfcfund.com/x",
    "https://files.hdfcfund.com/a%20b.pdf",
    "https://WWW.HDFCFUND.COM/x",
    "https://www.amfiindia.com/investor",
    "https://investor.sebi.gov.in/understanding_mf.html",
])
def test_allowed_urls(url):
    assert is_allowed_url(url)


@pytest.mark.parametrize("url", [
    "",
    "hdfcfund.com",
    "http://www.hdfcfund.com",
    "ftp://hdfcfund.com",
    "javascript:alert(1)",
    "https://hdfcfund.com.example.org",
    "https://evil-hdfcfund.com",
    "https://example.org/hdfcfund.com",
    "https://example.org?u=https://hdfcfund.com",
    "https://hdfcfund.com@example.org",
    "https://user@hdfcfund.com",
    "https://example.org\\@hdfcfund.com",
    "https://hdfcfund.com:8443",
    "https://hdfcfund.com.",
    "https://[bad",
    "https://groww.in/mutual-funds/sbi-small-cap-fund-direct-growth",
    "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth?x=1",
])
def test_rejected_urls(url):
    assert not is_allowed_url(url)


def _broken_config(tmp_path, filename, old, new):
    for f in CONFIG_DIR.glob("*.yaml"):
        shutil.copy(f, tmp_path)
    path = tmp_path / filename
    path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("filename,old,new", [
    ("schemes.yaml", "id: small-cap", "id: mid-cap"),
    ("schemes.yaml", "smallcap]", "midcap]"),
    ("sources.yaml", "https://www.amfiindia.com/investor", "https://example.org"),
    ("sources.yaml", "amc_home:", "other:"),
])
def test_invalid_config_is_rejected(tmp_path, filename, old, new):
    with pytest.raises(ValueError):
        load_registry(_broken_config(tmp_path, filename, old, new))
