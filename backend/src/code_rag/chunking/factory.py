"""Factory: picks the chunking strategy."""

from __future__ import annotations

import logging
from enum import Enum

from code_rag.chunking.native_chunker import NativeChunker, find_native_binary
from code_rag.chunking.treesitter_chunker import TreeSitterChunker
from code_rag.domain.ports import Chunker

logger = logging.getLogger(__name__)


class ChunkerMode(str, Enum):
    AUTO = "auto"
    NATIVE = "native"
    PYTHON = "python"


def create_chunker(mode: ChunkerMode = ChunkerMode.AUTO, binary: str | None = None,
                   max_bytes: int | None = None) -> Chunker:
    """``auto`` prefers the native binary and falls back to the Python bindings."""
    if mode is ChunkerMode.PYTHON:
        return TreeSitterChunker(max_bytes=max_bytes)

    path = find_native_binary(binary)
    if path is not None:
        return NativeChunker(path, max_bytes=max_bytes)
    if mode is ChunkerMode.NATIVE:
        raise FileNotFoundError("native code-chunker binary not found (set CODE_RAG_CHUNKER_BIN)")
    logger.info("native chunker not found, using the Python Tree-sitter fallback")
    return TreeSitterChunker(max_bytes=max_bytes)
