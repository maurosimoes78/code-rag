"""Dependency-free embedder based on the hashing trick.

It needs no model download, is fully deterministic and fast, which makes it
the right choice for tests, CI and air-gapped machines. Retrieval quality is
lexical (identifier overlap), not semantic.
"""

from __future__ import annotations

import re
import zlib
from collections.abc import Sequence

import numpy as np

_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+[0-9]*|[0-9]+")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def tokenize(text: str) -> list[str]:
    """Identifiers plus their camelCase / snake_case parts, lower-cased."""
    tokens: list[str] = []
    for identifier in _IDENTIFIER.findall(text):
        lowered = identifier.lower()
        tokens.append(lowered)
        parts = [part.lower() for part in _WORD.findall(identifier)]
        if len(parts) > 1:
            tokens.extend(parts)
    return tokens


class HashingEmbedder:
    """Strategy: signed feature hashing of tokens and token bigrams."""

    def __init__(self, dimension: int = 1024) -> None:
        self._dimension = dimension

    @property
    def name(self) -> str:
        return f"hashing-{self._dimension}"

    @property
    def dimension(self) -> int:
        return self._dimension

    def _vector(self, text: str) -> np.ndarray:
        vector = np.zeros(self._dimension, dtype=np.float32)
        tokens = tokenize(text)
        features = tokens + [f"{a} {b}" for a, b in zip(tokens, tokens[1:], strict=False)]
        for feature in features:
            digest = zlib.crc32(feature.encode("utf-8"))
            sign = 1.0 if digest & 0x80000000 else -1.0
            vector[digest % self._dimension] += sign
        norm = float(np.linalg.norm(vector))
        return vector / norm if norm > 0 else vector

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self._dimension), dtype=np.float32)
        return np.vstack([self._vector(text) for text in texts])

    def embed_query(self, text: str) -> np.ndarray:
        return self._vector(text)
