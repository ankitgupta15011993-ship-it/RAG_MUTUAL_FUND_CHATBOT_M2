from types import SimpleNamespace

from app.config import get_settings
from app.index.store import Hit
from app.ingest.snapshot import load_active
from app.models import Chunk


class MemoryStore:
    def __init__(self, chunks: list[Chunk] | None = None, snapshot_id: str = "test",
                 similarities: dict[str, float] | None = None):
        if chunks is None:
            snapshot = load_active(get_settings().snapshot_dir)
            chunks = snapshot.chunks
            snapshot_id = snapshot.meta.snapshot_id
        self._chunks = list(chunks)
        self.snapshot = SimpleNamespace(meta=SimpleNamespace(snapshot_id=snapshot_id),
                                        chunks=self._chunks)
        self.similarities = similarities or {}

    def chunks_for(self, scheme_id: str, topic: str | None = None) -> list[Chunk]:
        return [c for c in self._chunks
                if c.scheme_id == scheme_id and (topic is None or c.topic == topic)]

    def search(self, query: str, scheme_id: str, k: int) -> list[Hit]:
        hits = []
        for chunk in self.chunks_for(scheme_id):
            score = self.similarities.get(chunk.chunk_id, 0.91)
            hits.append(Hit(chunk, score))
        hits.sort(key=lambda h: (-h.similarity, h.chunk.chunk_id))
        return hits[:k]


def chunk_map(store: MemoryStore | None = None) -> dict[str, Chunk]:
    store = store or MemoryStore()
    return {c.chunk_id: c for c in store.snapshot.chunks}
