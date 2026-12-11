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
        # The protocol is one path per line, so a name containing a newline cannot be sent.
        sendable = [file for file in batch if "\n" not in str(file.absolute_path)]
        for file in batch:
            if "\n" in str(file.absolute_path):
                yield FileChunks(file.path, file.language, error="file name contains a newline")
        if not sendable:
            return
        # os.fsencode keeps names that are not valid UTF-8 byte-exact on POSIX.
        stdin = b"\n".join(os.fsencode(file.absolute_path) for file in sendable)
        completed = subprocess.run(self._command(), input=stdin, capture_output=True, check=False)
        if completed.returncode != 0:
            raise NativeChunkerError(completed.stderr.decode("utf-8", errors="replace").strip())
        lines = [line for line in completed.stdout.splitlines() if line.strip()]
        if len(lines) != len(sendable):
            raise NativeChunkerError(f"expected {len(sendable)} results, got {len(lines)}")
        # Results come back in input order, which avoids matching on re-encoded paths.
        for source, line in zip(sendable, lines, strict=True):
            document = json.loads(line)
            if document.get("error"):
                yield FileChunks(source.path, source.language, error=document["error"])
                continue
            chunks = tuple(
                RawChunk(c["kind"], c["symbol"], c["start_line"], c["end_line"], c["text"])
                for c in document["chunks"]
            )
            yield FileChunks(source.path, document["language"] or source.language, chunks)
