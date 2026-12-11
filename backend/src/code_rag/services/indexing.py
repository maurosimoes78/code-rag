"""Incremental indexing: only new or changed files are chunked, and only new
chunks are embedded."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from code_rag.domain.models import Chunk, FileChunks, IndexReport
from code_rag.domain.ports import (
    Chunker,
    ChunkRepository,
    Embedder,
    FileManifest,
    FileState,
    IndexMetadata,
    IndexObserver,
    UnitOfWork,
    VectorStore,
)
from code_rag.services.scanner import RepositoryScanner, ScannedFile


def embedding_text(chunk: Chunk) -> str:
    """What gets embedded: a short header (language, kind, symbol, path) and the code."""
    return f"{chunk.language} {chunk.kind} {chunk.symbol}\n{chunk.path}\n{chunk.text}"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class NullObserver:
    """Null Object for callers that do not track progress."""

    def on_started(self, total_files: int) -> None:
        pass

    def on_file_done(self, path: str, status: str) -> None:
        pass

    def on_finished(self) -> None:
        pass


@dataclass(frozen=True, slots=True)
class _PendingFile:
    scanned: ScannedFile
    sha256: str
    status: str  # "added" | "modified"


@dataclass(slots=True)
class IndexStores:
    """Parameter Object grouping the persistence ports the indexer writes to."""

    vectors: VectorStore
    chunks: ChunkRepository
    manifest: FileManifest
    metadata: IndexMetadata
    unit_of_work: UnitOfWork


class IndexingService:
    def __init__(self, scanner: RepositoryScanner, chunker: Chunker, embedder: Embedder,
                 stores: IndexStores, batch_size: int = 64, chunking_signature: str = "") -> None:
        """``chunking_signature`` identifies the chunking rules (spec version, size limit):
        when it changes, every file must be chunked again."""
        self._scanner = scanner
        self._chunking_signature = chunking_signature
        self._chunker = chunker
        self._embedder = embedder
        self._stores = stores
        self._batch_size = batch_size

    def _ensure_compatible(self) -> None:
        """Vectors from another embedder, backend or chunking regime are meaningless here: start over."""
        metadata = self._stores.metadata
        signature = "|".join((self._embedder.name, str(self._embedder.dimension),
                              self._stores.vectors.name, self._chunking_signature))
        if metadata.get("signature") != signature:
            self._invalidate()
            metadata.set("signature", signature)

    def _invalidate(self) -> None:
        self._stores.vectors.reset()
        self._stores.unit_of_work.clear()

    def index(self, root: Path, observer: IndexObserver | None = None) -> IndexReport:
        observer = observer or NullObserver()
        started = time.perf_counter()
        report = IndexReport()
        self._ensure_compatible()
        scanned = self._scanner.scan(root)
        report.files_scanned = len(scanned)
        observer.on_started(len(scanned))

        try:
            with self._stores.unit_of_work.transaction():
                pending = self._detect_changes(scanned, report, observer)
                self._remove_deleted({f.source.path for f in scanned}, report, observer)
                self._index_files(pending, report, observer)
                self._stores.vectors.flush()
        except BaseException:
            # SQLite rolled back, but vector writes may already be applied: the two
            # stores no longer agree, so drop both and let the next run rebuild.
            self._invalidate()
            raise

        report.seconds = round(time.perf_counter() - started, 3)
        observer.on_finished()
        return report

    def _detect_changes(self, scanned: Sequence[ScannedFile], report: IndexReport,
                        observer: IndexObserver) -> list[_PendingFile]:
        manifest = self._stores.manifest
        pending: list[_PendingFile] = []
        for file in scanned:
            path = file.source.path
            state = manifest.get(path)
            if state and state.size == file.size and state.mtime_ns == file.mtime_ns:
                report.files_unchanged += 1
                observer.on_file_done(path, "unchanged")
                continue
            sha = file_sha256(file.source.absolute_path)
            if state and state.sha256 == sha:
                manifest.put(path, FileState(sha, file.size, file.mtime_ns))
                report.files_unchanged += 1
                observer.on_file_done(path, "unchanged")
                continue
            pending.append(_PendingFile(file, sha, "modified" if state else "added"))
        return pending

    def _remove_deleted(self, present: set[str], report: IndexReport, observer: IndexObserver) -> None:
        for path in sorted(self._stores.manifest.paths() - present):
            ids = self._stores.chunks.ids_for_path(path)
            self._stores.vectors.delete(ids)
            self._stores.chunks.delete_ids(ids)
            self._stores.manifest.remove(path)
            report.files_deleted += 1
            report.chunks_removed += len(ids)
            observer.on_file_done(path, "deleted")

    def _index_files(self, files: Sequence[_PendingFile], report: IndexReport, observer: IndexObserver) -> None:
        by_path = {file.scanned.source.path: file for file in files}
        to_embed: list[Chunk] = []
        for result in self._chunker.chunk_files([file.scanned.source for file in files]):
            file = by_path[result.path]
            if result.error is not None:
                report.files_failed += 1
                report.errors.append(f"{result.path}: {result.error}")
                observer.on_file_done(result.path, "failed")
                continue
            to_embed.extend(self._apply_file(file, result, report))
            observer.on_file_done(result.path, file.status)
            if len(to_embed) >= self._batch_size:
                self._embed(to_embed, report)
                to_embed = []
        self._embed(to_embed, report)

    def _apply_file(self, file: _PendingFile, result: FileChunks, report: IndexReport) -> list[Chunk]:
        """Replaces the chunks of one file and returns those that need a vector."""
        chunks = Chunk.from_file(result)
        old_ids = self._stores.chunks.ids_for_path(result.path)
        removed = old_ids - {chunk.id for chunk in chunks}
        self._stores.vectors.delete(removed)
        self._stores.chunks.delete_ids(removed)
        self._stores.chunks.upsert(chunks)  # refreshes line numbers of moved chunks
        self._stores.manifest.put(result.path, FileState(file.sha256, file.scanned.size, file.scanned.mtime_ns))

        new = [chunk for chunk in chunks if chunk.id not in old_ids]
        report.chunks_removed += len(removed)
        report.chunks_reused += len(chunks) - len(new)
        if file.status == "added":
            report.files_added += 1
        else:
            report.files_modified += 1
        return new

    def _embed(self, chunks: Sequence[Chunk], report: IndexReport) -> None:
        if not chunks:
            return
        vectors = self._embedder.embed_documents([embedding_text(chunk) for chunk in chunks])
        self._stores.vectors.upsert([chunk.id for chunk in chunks], vectors)
        report.chunks_embedded += len(chunks)
