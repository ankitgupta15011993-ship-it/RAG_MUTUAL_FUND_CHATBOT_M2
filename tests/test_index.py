import hashlib
import math
import re
import shutil

import pytest

from app.config import get_settings
from app.index.embeddings import BGE_QUERY_PREFIX, FastEmbedder
from app.index.store import MARKER, load_or_build
from app.ingest.__main__ import run
from app.sources import get_registry
from tests.conftest import fake_fetch


def _vec(text):
    v = [0.01] * 64
    for word in re.findall(r"\w+", text.lower()):
        v[int(hashlib.md5(word.encode()).hexdigest(), 16) % 64] += 1
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


class FakeEmbedder:
    def __init__(self, name="BAAI/bge-small-en-v1.5"):
        self.model_name, self.builds = name, 0

    def embed_passages(self, texts):
        self.builds += 1
        return [_vec(t) for t in texts]

    def embed_query(self, query):
        return _vec(query)


class RecordingModel:
    def __init__(self):
        self.passages, self.queries = [], []

    def passage_embed(self, texts, batch_size):
        self.passages += texts
        return [[0.0] for _ in texts]

    def query_embed(self, query):
        self.queries.append(query)
        return iter([[0.0]])


def test_prefix_only_on_queries():
    model = RecordingModel()
    e = FastEmbedder("m", "", model=model)
    e.embed_passages(["chunk"])
    e.embed_query("what is exit load")
    e.embed_query(BGE_QUERY_PREFIX + "what is exit load")
    assert model.passages == ["chunk"]
    assert model.queries == [BGE_QUERY_PREFIX + "what is exit load"] * 2


def test_fastembed_adds_no_prefix():
    s = get_settings()
    if not s.fastembed_cache_path.exists():
        pytest.skip("FastEmbed model not cached")
    from fastembed import TextEmbedding
    model = TextEmbedding(s.embedding_model, cache_dir=str(s.fastembed_cache_path),
                          local_files_only=True)
    plain = list(model.embed(["exit load"]))[0].tolist()
    assert list(model.query_embed("exit load"))[0].tolist() == pytest.approx(plain, abs=1e-5)
    assert list(model.passage_embed(["exit load"]))[0].tolist() == pytest.approx(plain, abs=1e-5)


@pytest.fixture
def published(settings):
    return run(fake_fetch, settings, get_registry())


def test_build_reuse_and_search(settings, published):
    e = FakeEmbedder()
    store = load_or_build(settings, e)
    assert store.count() == published.chunk_count
    hits = store.search("expense ratio", "elss", 4)
    assert len(hits) == 4 and all(h.chunk.scheme_id == "elss" for h in hits)
    assert hits == sorted(hits, key=lambda h: -h.similarity)
    assert len(store.search("x", "elss", 100)) == len(store.chunks_for("elss"))
    assert store.search("x", "unknown", 4) == []
    assert len(store.chunks_for("elss", "lock_in")) == 1
    store.close()
    load_or_build(settings, e).close()
    assert e.builds == 1


def test_rebuilds_when_missing_incomplete_or_stale(settings, published):
    e = FakeEmbedder()
    load_or_build(settings, e).close()
    path = settings.index_dir / published.snapshot_id
    shutil.rmtree(path)
    load_or_build(settings, e).close()
    (path / MARKER).unlink()
    load_or_build(settings, e).close()
    assert e.builds == 3
    other = FakeEmbedder("other-model")
    load_or_build(settings, other).close()
    assert other.builds == 1
