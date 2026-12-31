import json
from pathlib import Path

import pytest

from app.config import Settings
from app.sources import get_registry

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def page(data: dict) -> str:
    blob = json.dumps({"props": {"pageProps": {"mfServerSideData": data}}})
    return f'<html><script id="__NEXT_DATA__" type="application/json">{blob}</script></html>'


def fake_fetch(url: str) -> str:
    scheme = next(s for s in get_registry().schemes if s.url == url)
    name = scheme.id if (FIXTURES / f"{scheme.id}.json").exists() else "large-cap"
    data = load_fixture(name)
    data["search_id"] = url.rsplit("/", 1)[-1]
    return page(data)


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, snapshot_dir=tmp_path / "snapshots",
                    processed_data_path=tmp_path / "processed" / "schemes.json",
                    index_dir=tmp_path / "index")
