import json
import subprocess
import sys
from datetime import date, datetime, timedelta

import httpx
import pytest

from app.config import ROOT_DIR, Settings
from app.ingest import IngestError, groww
from app.ingest.__main__ import IST, refresh, run
from app.ingest.chunks import build_chunks, curated_chunks, scheme_chunks, validate_chunks
from app.ingest.diff import change_report, content_hash, should_publish
from app.ingest.normalize import normalize
from app.ingest.snapshot import SnapshotError, load_active, prune
from app.models import SchemeFacts
from app.sources import get_registry
from app.text import contains_url, count_sentences
from tests.conftest import FIXTURES, fake_fetch, load_fixture, page

REG = get_registry()
DAY = date(2026, 12, 31)
NOW = datetime(2026, 12, 31, 10, 30, tzinfo=IST)


def facts(name="large-cap", **overrides):
    data = load_fixture(name) | overrides
    return normalize(data, REG.scheme(name), DAY)


def by_topic(f):
    return {c.topic: c for c in scheme_chunks(f)}


# Fetching and parsing

def _client(responses):
    calls = []

    def handler(request):
        calls.append(request)
        r = responses[min(len(calls), len(responses)) - 1]
        if isinstance(r, Exception):
            raise r
        return httpx.Response(r, text="ok")
    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_fetch_retries_then_succeeds():
    client, calls = _client([503, httpx.ConnectTimeout("t"), 200])
    assert groww.fetch_page(client, "https://groww.in/x", sleep=lambda s: None) == "ok"
    assert len(calls) == 3


@pytest.mark.parametrize("status,attempts", [(500, 3), (429, 3), (404, 1)])
def test_fetch_gives_up(status, attempts):
    client, calls = _client([status])
    with pytest.raises(IngestError):
        groww.fetch_page(client, "https://groww.in/x", sleep=lambda s: None)
    assert len(calls) == attempts


@pytest.mark.parametrize("html", [
    "<html>captcha</html>",
    '<script id="__NEXT_DATA__">not json</script>',
    '<script id="__NEXT_DATA__">{"props": {}}</script>',
    page(None),
])
def test_parse_rejects_bad_pages(html):
    with pytest.raises(IngestError):
        groww.parse_page(html, REG.scheme("elss"))


@pytest.mark.parametrize("override", [
    {"search_id": "other"}, {"amc": "SBI"}, {"plan_type": "Regular"},
    {"scheme_type": "IDCW"}, {"closed_scheme": True},
])
def test_parse_rejects_wrong_scheme(override):
    with pytest.raises(IngestError):
        groww.parse_page(page(load_fixture("elss") | override), REG.scheme("elss"))


# Normalization

def test_normalize_uses_current_fields():
    raw = load_fixture("large-cap")
    f = facts()
    assert f.riskometer == raw["return_stats"][0]["risk"]
    assert raw["fund_manager"] not in f.fund_managers
    assert f.fund_managers == sorted(m["person_name"] for m in raw["fund_manager_details"])
    assert f.lock_in is None


def test_elss_fields():
    f = facts("elss")
    assert f.lock_in == "3 years" and f.exit_load == "Nil"
    assert "no exit load" in by_topic(f)["exit_load"].fallback_answer


def test_unavailable_investments():
    gold = facts("gold-fof")
    assert gold.min_sip is None and not gold.sip_allowed
    assert "not allowed" in by_topic(gold)["min_sip"].fallback_answer
    defence = by_topic(facts("defence"))
    assert "not allowed" in defence["min_lumpsum"].fallback_answer
    assert "₹" in defence["min_sip"].fallback_answer


def test_zero_minimum_with_flag_true_has_no_chunk():
    assert "min_sip" not in by_topic(facts(min_sip_investment=0))


def test_text_cleanup_and_optional_fields():
    f = facts(exit_load=" <b>Exit load of 1%</b>\n", aum=None, description=None,
              fund_manager_details=None)
    assert f.exit_load == "Exit load of 1%"
    assert not {"aum", "objective", "fund_manager"} & by_topic(f).keys()


@pytest.mark.parametrize("override", [
    {"expense_ratio": None}, {"expense_ratio": "9"}, {"expense_ratio": "abc"},
    {"exit_load": ""}, {"benchmark_name": None}, {"return_stats": []},
    {"return_stats": [{"risk": "Extreme"}]}, {"sip_allowed": None},
])
def test_invalid_fields(override):
    with pytest.raises(IngestError):
        facts(**override)


def test_missing_key():
    data = load_fixture("elss")
    del data["lock_in"]
    with pytest.raises(IngestError):
        normalize(data, REG.scheme("elss"), DAY)


def test_excluded_data_absent():
    f = facts()
    blob = f.model_dump_json() + "".join(c.model_dump_json() for c in scheme_chunks(f))
    for banned in ("12.34", "987.65", "return1y", "groww_rating", "nav"):
        assert banned not in blob


# Chunks

def test_long_exit_load_fallback_is_shortened():
    c = by_topic(facts(exit_load="One. Two. Three. Four."))["exit_load"]
    assert count_sentences(c.fallback_answer) <= 3


def test_curated_content_valid():
    chunks = curated_chunks()
    validate_chunks(chunks, REG)
    topics = {c.topic for c in chunks}
    assert {"account_statement", "capital_gains_statement", "consolidated_statement"} <= topics


@pytest.mark.parametrize("content", [None, "a: [", "sources: {}", "sources: {}\nentries: []"])
def test_bad_curated_content(tmp_path, content):
    path = tmp_path / "c.yaml"
    if content is not None:
        path.write_text(content)
    with pytest.raises(IngestError):
        curated_chunks(path)


def test_chunk_validation():
    c = scheme_chunks(facts())[0]
    for bad in ([c, c], [c.model_copy(update={"source_url": "https://example.org"})],
                [c.model_copy(update={"fallback_answer": "A b. C d. E f. G h."})],
                [c.model_copy(update={"fallback_answer": "See www.example.com."})]):
        with pytest.raises(IngestError):
            validate_chunks(bad, REG)


# Snapshots

def test_publish_and_load(settings):
    meta = run(fake_fetch, settings, REG, now=NOW)
    snap = load_active(settings.snapshot_dir)
    assert snap.meta == meta and len(snap.chunks) == meta.chunk_count
    assert meta.snapshot_id == "20261231-1030"
    records = json.loads(settings.processed_data_path.read_text(encoding="utf-8"))
    assert len(records) == 13
    assert run(fake_fetch, settings, REG, now=NOW).snapshot_id == meta.snapshot_id


def test_failed_run_keeps_active_snapshot(settings):
    meta = run(fake_fetch, settings, REG, now=NOW)
    before = settings.processed_data_path.read_bytes()
    last = REG.schemes[-1].url

    def flaky(url):
        return "<html></html>" if url == last else fake_fetch(url)

    with pytest.raises(IngestError):
        run(flaky, settings, REG, now=NOW + timedelta(days=1))
    assert load_active(settings.snapshot_dir).meta == meta
    assert settings.processed_data_path.read_bytes() == before
    assert snapshot_ids(settings) == [meta.snapshot_id]


def test_hash_ignores_dates_only(settings):
    a = run(fake_fetch, settings, REG, now=NOW)
    b = run(fake_fetch, settings, REG, now=NOW + timedelta(days=1))
    assert a.content_hash == b.content_hash
    assert a.snapshot_id == b.snapshot_id
    f1, f2 = [facts()], [facts(expense_ratio="1.5")]
    assert content_hash(f1, build_chunks(f1, REG)) != content_hash(f2, build_chunks(f2, REG))


def snapshot_ids(settings):
    return sorted(p.name for p in settings.snapshot_dir.iterdir()
                  if p.is_dir() and not p.name.startswith("."))


def fetch_expense(value: str):
    def fetch(url):
        scheme = next(s for s in REG.schemes if s.url == url)
        name = scheme.id if (FIXTURES / f"{scheme.id}.json").exists() else "large-cap"
        data = load_fixture(name)
        data["search_id"] = url.rsplit("/", 1)[-1]
        data["expense_ratio"] = value
        return page(data)
    return fetch


def test_unchanged_run_skips_publish(settings):
    first = refresh(fake_fetch, settings, REG, now=NOW)
    before = settings.processed_data_path.read_bytes()
    second = refresh(fake_fetch, settings, REG, now=NOW + timedelta(days=1))
    assert first.published and not second.published
    assert second.meta == first.meta
    assert settings.processed_data_path.read_bytes() == before
    assert snapshot_ids(settings) == [first.meta.snapshot_id]
    assert "No content changes" in second.report
    snap = load_active(settings.snapshot_dir)
    records = [SchemeFacts(**r) for r in
               json.loads(settings.processed_data_path.read_text(encoding="utf-8"))]
    assert not should_publish(first.meta, records, snap.chunks)


def test_changed_run_publishes_and_reports(settings):
    first = refresh(fake_fetch, settings, REG, now=NOW)
    second = refresh(fetch_expense("1.5"), settings, REG, now=NOW)
    assert second.published and second.meta.snapshot_id == "20261231-1030-2"
    assert "expense_ratio" in second.report
    assert first.meta.snapshot_id in second.report
    assert snapshot_ids(settings) == [first.meta.snapshot_id, second.meta.snapshot_id]
    doubled = change_report(
        [facts()], build_chunks([facts()], REG),
        [facts(expense_ratio="2.0")], build_chunks([facts(expense_ratio="2.0")], REG),
        previous_id=first.meta.snapshot_id, snapshot_id=second.meta.snapshot_id)
    assert "WARNING" in doubled and "at least 2x" in doubled


def test_three_changed_runs_keep_two_snapshots(settings):
    ids = []
    for i, ratio in enumerate(("1.0", "1.1", "1.2")):
        outcome = refresh(fetch_expense(ratio), settings, REG, now=NOW + timedelta(days=i))
        assert outcome.published
        ids.append(outcome.meta.snapshot_id)
    assert snapshot_ids(settings) == ids[-2:]
    assert load_active(settings.snapshot_dir).meta.snapshot_id == ids[-1]


def test_prune_keeps_named_snapshots(tmp_path):
    for name in ("old", "keep-a", "keep-b", ".tmp-hide"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "x").write_text("x")
    prune(tmp_path, {"keep-a", "keep-b"})
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == [".tmp-hide", "keep-a", "keep-b"]


def test_ingest_workflow_and_rollback_docs():
    workflow = (ROOT_DIR / ".github" / "workflows" / "ingest.yml").read_text(encoding="utf-8")
    assert 'cron: "0 5 * * *"' in workflow
    assert "workflow_dispatch" in workflow
    assert "contents: write" in workflow
    assert "concurrency:" in workflow
    assert "ingest" in workflow
    assert "data/processed" in workflow and "data/snapshots" in workflow
    rollback = (ROOT_DIR / "docs" / "rollback.md").read_text(encoding="utf-8").lower()
    assert "pause" in rollback and "revert" in rollback


def test_job_summary_written(tmp_path, monkeypatch):
    from app.ingest.__main__ import _write_summary

    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    _write_summary("## Snapshot change report\n")
    assert summary.read_text(encoding="utf-8") == "## Snapshot change report\n"


def test_missing_snapshot(tmp_path):
    with pytest.raises(SnapshotError):
        load_active(tmp_path)
    (tmp_path / "CURRENT").write_text("nope")
    with pytest.raises(SnapshotError):
        load_active(tmp_path)


# Repository checks

def test_committed_snapshot_is_valid():
    s = Settings(_env_file=None)
    snap = load_active(s.snapshot_dir)
    records = [SchemeFacts(**r) for r in
               json.loads(s.processed_data_path.read_text(encoding="utf-8"))]
    assert [r.scheme_id for r in records] == [x.id for x in REG.schemes]
    validate_chunks(snap.chunks, REG)
    assert content_hash(records, snap.chunks) == snap.meta.content_hash
    assert not any(contains_url(c.fallback_answer) for c in snap.chunks)


def test_import_isolation():
    code = ("import sys, importlib; importlib.import_module(sys.argv[1]);"
            "print(','.join(m for m in sys.argv[2:] if m in sys.modules))")
    for module, banned in [("app.ingest.__main__", ["fastembed", "chromadb", "groq", "fastapi"]),
                           ("app.ingest.snapshot", ["httpx", "bs4"])]:
        out = subprocess.run([sys.executable, "-c", code, module, *banned], cwd=ROOT_DIR,
                             capture_output=True, text=True, check=True).stdout
        assert out.strip() == ""
