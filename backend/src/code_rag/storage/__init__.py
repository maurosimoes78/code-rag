"""Persistence adapters: SQLite for chunk data, FAISS or Qdrant for vectors."""

from __future__ import annotations

from enum import Enum
from pathlib import Path

from code_rag.domain.ports import VectorStore


class VectorBackend(str, Enum):
    FAISS = "faiss"
    QDRANT = "qdrant"


def create_vector_store(backend: VectorBackend, index_dir: Path, dimension: int,
                        qdrant_location: str | None = None, collection: str = "code_chunks") -> VectorStore:
    """Factory Method: the store is chosen by configuration, callers only see the port."""
    if backend is VectorBackend.QDRANT:
        from code_rag.storage.qdrant_store import QdrantVectorStore

        location = qdrant_location or str(index_dir / "qdrant")
        return QdrantVectorStore.connect(location, collection, dimension)

    from code_rag.storage.faiss_store import FaissVectorStore

    return FaissVectorStore(index_dir, dimension)


__all__ = ["VectorBackend", "create_vector_store"]
