"""Composition root: the only place that knows which adapter backs each port."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from code_rag.chunking import create_chunker, default_catalog
from code_rag.config import Settings
from code_rag.domain.ports import Chunker, ChunkRepository, Embedder, FileManifest, VectorStore
from code_rag.embedding import create_embedder
from code_rag.services.indexing import IndexingService, IndexStores
from code_rag.services.jobs import IndexJobRunner
from code_rag.services.scanner import RepositoryScanner
from code_rag.services.search import SearchService
from code_rag.storage import create_vector_store
from code_rag.storage.sqlite_store import (
    SqliteChunkRepository,
    SqliteDatabase,
    SqliteFileManifest,
    SqliteIndexMetadata,
)


@dataclass(slots=True)
class Container:
    settings: Settings
    chunker: Chunker
    embedder: Embedder
    vectors: VectorStore
    chunks: ChunkRepository
    manifest: FileManifest
    database: SqliteDatabase
    indexing: IndexingService
    search: SearchService
    jobs: IndexJobRunner

    def stats(self) -> dict[str, Any]:
        return {
            "repository": str(self.settings.repo_path),
            "files": len(self.manifest.paths()),
            "chunks": self.chunks.count(),
            "vectors": self.vectors.count(),
            "languages": self.chunks.languages(),
            "chunker": self.chunker.name,
            "embedder": self.embedder.name,
            "vector_backend": self.vectors.name,
        }

    def close(self) -> None:
        self.jobs.wait()
        self.database.close()


def build_container(settings: Settings, embedder: Embedder | None = None) -> Container:
    """Wires every collaborator; ``embedder`` may be injected (e.g. by tests)."""
    index_dir = settings.index_path
    index_dir.mkdir(parents=True, exist_ok=True)

    catalog = default_catalog()
    chunker = create_chunker(settings.chunker, settings.chunker_bin, settings.max_chunk_bytes)
    embedder = embedder or create_embedder(settings.embedder, settings.embedding_model, settings.model_cache_dir)
    # One Qdrant collection per repository, so several repositories can share a server.
    collection = settings.qdrant_collection or "code_chunks_" + hashlib.sha1(
        str(settings.repo_path).encode("utf-8"), usedforsecurity=False).hexdigest()[:12]
    vectors = create_vector_store(settings.vector_backend, index_dir, embedder.dimension,
                                  settings.qdrant_location, collection)

    database = SqliteDatabase(index_dir / "index.sqlite3")
    chunks = SqliteChunkRepository(database)
    manifest = SqliteFileManifest(database)
    stores = IndexStores(vectors, chunks, manifest, SqliteIndexMetadata(database), database)

    scanner = RepositoryScanner(catalog, max_file_bytes=settings.max_file_bytes)
    chunking_signature = f"spec-{catalog.version}|max-{settings.max_chunk_bytes or catalog.rules.max_bytes}"
    indexing = IndexingService(scanner, chunker, embedder, stores, batch_size=settings.embed_batch_size,
                               chunking_signature=chunking_signature)
    search = SearchService(embedder, vectors, chunks)
    jobs = IndexJobRunner(indexing, settings.repo_path)
    return Container(settings, chunker, embedder, vectors, chunks, manifest, database, indexing, search, jobs)
