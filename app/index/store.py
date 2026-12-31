"""Build and load the ChromaDB index for the active snapshot."""

import json
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import Settings, get_settings
from app.index.embeddings import Embedder, get_embedder
from app.ingest.snapshot import Snapshot, load_active
from app.models import Chunk

log = logging.getLogger(__name__)
COLLECTION = "chunks"
MARKER = "complete.json"


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    similarity: float


class VectorStore:
    def __init__(self, client, collection, snapshot: Snapshot, embedder: Embedder):
        self._client = client
        self._collection = collection
        self.snapshot = snapshot
        self._embedder = embedder
        self._chunks = {c.chunk_id: c for c in snapshot.chunks}

    def count(self) -> int:
        return self._collection.count()

    def chunks_for(self, scheme_id: str, topic: str | None = None) -> list[Chunk]:
        return [c for c in self.snapshot.chunks
                if c.scheme_id == scheme_id and (topic is None or c.topic == topic)]

    def search(self, query: str, scheme_id: str, k: int) -> list[Hit]:
        available = len(self.chunks_for(scheme_id))
        if not available or k <= 0:
            return []
        result = self._collection.query(
            query_embeddings=[self._embedder.embed_query(query)],
            n_results=min(k, available), where={"scheme_id": scheme_id},
            include=["distances"])
        hits = [Hit(self._chunks[i], 1.0 - d)
                for i, d in zip(result["ids"][0], result["distances"][0])]
        return sorted(hits, key=lambda h: (-h.similarity, h.chunk.chunk_id))

    def close(self) -> None:
        self._client.close()


def _client(path: Path):
    return chromadb.PersistentClient(path=str(path),
                                     settings=ChromaSettings(anonymized_telemetry=False))


def _expected_marker(snapshot: Snapshot, embedder: Embedder) -> dict:
    return {"snapshot_id": snapshot.meta.snapshot_id,
            "content_hash": snapshot.meta.content_hash,
            "embedding_model": embedder.model_name,
            "chunk_count": len(snapshot.chunks)}


def _try_load(path: Path, snapshot: Snapshot, embedder: Embedder) -> VectorStore | None:
    try:
        marker = json.loads((path / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if marker != _expected_marker(snapshot, embedder):
        return None
    client = None
    try:
        client = _client(path)
        collection = client.get_collection(COLLECTION, embedding_function=None)
        if collection.count() == len(snapshot.chunks):
            return VectorStore(client, collection, snapshot, embedder)
    except Exception as exc:  # a corrupt index is rebuilt
        log.warning("Index unreadable, rebuilding: %s", type(exc).__name__)
    if client is not None:
        client.close()
    return None


def _build(path: Path, snapshot: Snapshot, embedder: Embedder) -> VectorStore:
    """Build in place and write the marker last, since ChromaDB locks files on Windows."""
    vectors = embedder.embed_passages([c.text for c in snapshot.chunks])
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    client = _client(path)
    try:
        collection = client.create_collection(
            COLLECTION, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None)
        collection.add(
            ids=[c.chunk_id for c in snapshot.chunks], embeddings=vectors,
            metadatas=[{"scheme_id": c.scheme_id, "topic": c.topic, "source_id": c.source_id}
                       for c in snapshot.chunks])
        (path / MARKER).write_text(json.dumps(_expected_marker(snapshot, embedder)),
                                   encoding="utf-8")
    except Exception:
        client.close()
        raise
    return VectorStore(client, collection, snapshot, embedder)


def load_or_build(settings: Settings | None = None, embedder: Embedder | None = None,
                  force: bool = False) -> VectorStore:
    settings = settings or get_settings()
    snapshot = load_active(settings.snapshot_dir)
    embedder = embedder or get_embedder()
    if snapshot.meta.embedding_model != embedder.model_name:
        log.warning("Snapshot was created for %s; using %s",
                    snapshot.meta.embedding_model, embedder.model_name)
    path = settings.index_dir / snapshot.meta.snapshot_id
    store = None if force else _try_load(path, snapshot, embedder)
    return store or _build(path, snapshot, embedder)
