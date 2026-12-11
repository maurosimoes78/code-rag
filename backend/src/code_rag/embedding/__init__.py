"""Embedding strategies behind the ``Embedder`` port."""

from __future__ import annotations

from enum import Enum
from pathlib import Path

from code_rag.domain.ports import Embedder
from code_rag.embedding.fastembed_embedder import DEFAULT_MODEL, FastEmbedEmbedder
from code_rag.embedding.hashing import HashingEmbedder


class EmbedderKind(str, Enum):
    FASTEMBED = "fastembed"
    HASHING = "hashing"


def create_embedder(kind: EmbedderKind, model: str = DEFAULT_MODEL, cache_dir: Path | None = None) -> Embedder:
    """Factory Method for the configured embedder."""
    if kind is EmbedderKind.HASHING:
        return HashingEmbedder()
    return FastEmbedEmbedder(model=model, cache_dir=cache_dir)


__all__ = ["EmbedderKind", "FastEmbedEmbedder", "HashingEmbedder", "create_embedder"]
