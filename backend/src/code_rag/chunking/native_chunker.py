"""Adapter over the native ``code-chunker`` executable (C++ / Tree-sitter)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path

from code_rag.domain.models import FileChunks, RawChunk, SourceFile

BINARY_NAME = "code-chunker"
ENV_BINARY = "CODE_RAG_CHUNKER_BIN"


class NativeChunkerError(RuntimeError):
    pass


def find_native_binary(explicit: str | os.PathLike[str] | None = None) -> Path | None:
    """Looks for the executable: explicit path, $CODE_RAG_CHUNKER_BIN, then PATH."""
    for candidate in (explicit, os.environ.get(ENV_BINARY)):
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    found = shutil.which(BINARY_NAME)
    return Path(found) if found else None


class NativeChunker:
    """Adapter + Strategy: runs the native chunker as a child process.

    File paths go in through stdin and one JSON object per file comes back on
    stdout, so a whole batch costs a single process start.
    """

    name = "native"

    def __init__(self, binary: Path, max_bytes: int | None = None, batch_size: int = 512) -> None:
        self._binary = binary
        self._max_bytes = max_bytes
        self._batch_size = batch_size

    def chunk_files(self, files: Sequence[SourceFile]) -> Iterator[FileChunks]:
        for start in range(0, len(files), self._batch_size):
            yield from self._run_batch(files[start : start + self._batch_size])

    def _command(self) -> list[str]:
        command = [str(self._binary), "--files-from", "-"]
        if self._max_bytes:
            command += ["--max-bytes", str(self._max_bytes)]
        return command

    def _run_batch(self, batch: Sequence[SourceFile]) -> Iterator[FileChunks]:
        by_path = {str(file.absolute_path): file for file in batch}
        stdin = "\n".join(by_path).encode("utf-8")
        completed = subprocess.run(self._command(), input=stdin, capture_output=True, check=False)
        if completed.returncode != 0:
            raise NativeChunkerError(completed.stderr.decode("utf-8", errors="replace").strip())
        for line in completed.stdout.splitlines():
            if not line.strip():
                continue
            document = json.loads(line)
            source = by_path.get(document["path"])
            if source is None:
                raise NativeChunkerError(f"unexpected path in output: {document['path']}")
            if document.get("error"):
                yield FileChunks(source.path, source.language, error=document["error"])
                continue
            chunks = tuple(
                RawChunk(c["kind"], c["symbol"], c["start_line"], c["end_line"], c["text"])
                for c in document["chunks"]
            )
            yield FileChunks(source.path, document["language"] or source.language, chunks)
