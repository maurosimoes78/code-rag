"""Value objects shared by every layer."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True, slots=True)
class SourceFile:
    """A file selected for indexing. ``path`` is POSIX-style and relative to the repository."""

    path: str
    absolute_path: Path
    language: str


@dataclass(frozen=True, slots=True)
class RawChunk:
    """A chunk as produced by a chunker, before it gets an identity."""

    kind: str
    symbol: str
    start_line: int
    end_line: int
    text: str


@dataclass(frozen=True, slots=True)
class FileChunks:
    """The chunker output for one file."""

    path: str
    language: str
    chunks: tuple[RawChunk, ...] = ()
    error: str | None = None


@dataclass(frozen=True, slots=True)
class Chunk:
    """An indexed chunk.

    The id is content-addressed over everything that gets embedded (path,
    language, kind, symbol and text) plus an occurrence counter for duplicates,
    so a chunk that only moved inside its file keeps its id and its vector,
    while a renamed one is embedded again.
    """

    id: str
    path: str
    language: str
    kind: str
    symbol: str
    start_line: int
    end_line: int
    text: str

    @staticmethod
    def make_id(path: str, language: str, raw: RawChunk, occurrence: int) -> str:
        digest = hashlib.sha1(usedforsecurity=False)
        for part in (path, language, raw.kind, raw.symbol, raw.text, str(occurrence)):
            digest.update(part.encode("utf-8"))
            digest.update(b"\0")
        return digest.hexdigest()

    @classmethod
    def from_file(cls, file_chunks: FileChunks) -> list[Chunk]:
        """Assigns ids to the raw chunks of one file."""
        seen: dict[tuple[str, str, str], int] = {}
        result: list[Chunk] = []
        for raw in file_chunks.chunks:
            key = (raw.kind, raw.symbol, raw.text)
            occurrence = seen.get(key, 0)
            seen[key] = occurrence + 1
            result.append(
                cls(
                    id=cls.make_id(file_chunks.path, file_chunks.language, raw, occurrence),
                    path=file_chunks.path,
                    language=file_chunks.language,
                    kind=raw.kind,
                    symbol=raw.symbol,
                    start_line=raw.start_line,
                    end_line=raw.end_line,
                    text=raw.text,
                )
            )
        return result


@dataclass(frozen=True, slots=True)
class SearchHit:
    chunk: Chunk
    score: float


@dataclass(frozen=True, slots=True)
class SearchQuery:
    text: str
    limit: int = 10
    language: str | None = None
    path_prefix: str | None = None


@dataclass(slots=True)
class IndexReport:
    """Summary of one incremental indexing run."""

    files_scanned: int = 0
    files_added: int = 0
    files_modified: int = 0
    files_deleted: int = 0
    files_unchanged: int = 0
    files_failed: int = 0
    chunks_embedded: int = 0
    chunks_reused: int = 0
    chunks_removed: int = 0
    seconds: float = 0.0
    errors: list[str] = field(default_factory=list)
