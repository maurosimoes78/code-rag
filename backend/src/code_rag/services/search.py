"""Semantic search over the indexed chunks."""

from __future__ import annotations

from code_rag.domain.models import Chunk, SearchHit, SearchQuery
from code_rag.domain.ports import ChunkRepository, Embedder, VectorStore


def _matches(chunk: Chunk, query: SearchQuery) -> bool:
    if query.language and chunk.language != query.language:
        return False
    return not (query.path_prefix and not chunk.path.startswith(query.path_prefix))


class SearchService:
    def __init__(self, embedder: Embedder, vectors: VectorStore, chunks: ChunkRepository,
                 overfetch: int = 5) -> None:
        self._embedder = embedder
        self._vectors = vectors
        self._chunks = chunks
        self._overfetch = overfetch

    def search(self, query: SearchQuery) -> list[SearchHit]:
        if not query.text.strip() or query.limit <= 0:
            return []
        vector = self._embedder.embed_query(query.text)
        filtered = bool(query.language or query.path_prefix)
        candidates = query.limit * self._overfetch if filtered else query.limit
        total = self._vectors.count()
        while True:
            hits = self._collect(query, self._vectors.search(vector, candidates))
            # Filters are applied after retrieval: widen the candidate set until
            # enough hits pass them or the whole index has been considered.
            if len(hits) >= query.limit or candidates >= total:
                return hits[: query.limit]
            candidates *= 4

    def _collect(self, query: SearchQuery, results: list[tuple[str, float]]) -> list[SearchHit]:
        chunks = self._chunks.get_many([chunk_id for chunk_id, _ in results])
        return [
            SearchHit(chunks[chunk_id], score)
            for chunk_id, score in results
            if chunk_id in chunks and _matches(chunks[chunk_id], query)
        ]
