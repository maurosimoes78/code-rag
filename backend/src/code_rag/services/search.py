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
        filtered = bool(query.language or query.path_prefix)
        candidates = query.limit * self._overfetch if filtered else query.limit
        results = self._vectors.search(self._embedder.embed_query(query.text), candidates)
        chunks = self._chunks.get_many([chunk_id for chunk_id, _ in results])

        hits: list[SearchHit] = []
        for chunk_id, score in results:
            chunk = chunks.get(chunk_id)
            if chunk is None or not _matches(chunk, query):
                continue
            hits.append(SearchHit(chunk, score))
            if len(hits) == query.limit:
                break
        return hits
