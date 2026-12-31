"""FastEmbed wrapper. The BGE query prefix is applied only here."""

import threading
from functools import lru_cache
from typing import Protocol

from app.config import get_settings

BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    model_name: str

    def embed_passages(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, query: str) -> list[float]: ...


def with_query_prefix(query: str) -> str:
    query = query.strip()
    if query.lower().startswith(BGE_QUERY_PREFIX.strip().lower()):
        query = query[len(BGE_QUERY_PREFIX.strip()):].strip()
    return BGE_QUERY_PREFIX + query


class FastEmbedder:
    def __init__(self, model_name: str, cache_dir: str, threads: int = 1,
                 batch_size: int = 16, model=None):
        if model is None:
            from fastembed import TextEmbedding
            model = TextEmbedding(model_name=model_name, cache_dir=cache_dir, threads=threads)
        self.model_name = model_name
        self._model = model
        self._batch_size = batch_size
        self._lock = threading.Lock()

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        with self._lock:
            vectors = self._model.passage_embed(texts, batch_size=self._batch_size)
            return [[float(x) for x in v] for v in vectors]

    def embed_query(self, query: str) -> list[float]:
        with self._lock:
            vector = next(iter(self._model.query_embed(with_query_prefix(query))))
            return [float(x) for x in vector]


@lru_cache
def get_embedder() -> FastEmbedder:
    s = get_settings()
    return FastEmbedder(s.embedding_model, str(s.fastembed_cache_path),
                        s.embedding_threads, s.embedding_batch_size)
