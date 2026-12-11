"""Ports: the interfaces the application core depends on (Dependency Inversion).

Adapters live in ``chunking``, ``embedding`` and ``storage``; the services in
``services`` only ever see these protocols.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import numpy as np

from code_rag.domain.models import Chunk, FileChunks, SourceFile


@runtime_checkable
class Chunker(Protocol):
    """Strategy: splits source files into syntax-aware chunks."""

    @property
    def name(self) -> str: ...

    def chunk_files(self, files: Sequence[SourceFile]) -> Iterator[FileChunks]: ...


@runtime_checkable
class Embedder(Protocol):
    """Strategy: turns text into L2-normalised float32 vectors."""

    @property
    def name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


@runtime_checkable
class VectorStore(Protocol):
    """Strategy: nearest-neighbour search over chunk vectors, keyed by chunk id."""

    @property
    def name(self) -> str: ...

    def upsert(self, ids: Sequence[str], vectors: np.ndarray) -> None: ...

    def delete(self, ids: Iterable[str]) -> None: ...

    def search(self, vector: np.ndarray, limit: int) -> list[tuple[str, float]]: ...

    def count(self) -> int: ...

    def flush(self) -> None: ...

    def reset(self) -> None: ...


class ChunkRepository(Protocol):
    """Stores chunk metadata and text."""

    def ids_for_path(self, path: str) -> set[str]: ...

    def upsert(self, chunks: Sequence[Chunk]) -> None: ...

    def delete_ids(self, ids: Iterable[str]) -> None: ...

    def get_many(self, ids: Sequence[str]) -> dict[str, Chunk]: ...

    def count(self) -> int: ...

    def languages(self) -> dict[str, int]: ...


@dataclass(frozen=True, slots=True)
class FileState:
    sha256: str
    size: int
    mtime_ns: int


class FileManifest(Protocol):
    """Remembers what was indexed, so the next run only touches what changed."""

    def get(self, path: str) -> FileState | None: ...

    def put(self, path: str, state: FileState) -> None: ...

    def remove(self, path: str) -> None: ...

    def paths(self) -> set[str]: ...


class IndexMetadata(Protocol):
    """Key/value facts about the index (e.g. which embedder produced it)."""

    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str) -> None: ...


class UnitOfWork(Protocol):
    """Groups the writes of an indexing run into one transaction."""

    def transaction(self) -> AbstractContextManager[None]: ...

    def clear(self) -> None: ...


class IndexObserver(Protocol):
    """Observer: receives progress events from the indexing service."""

    def on_started(self, total_files: int) -> None: ...

    def on_file_done(self, path: str, status: str) -> None: ...

    def on_finished(self) -> None: ...
