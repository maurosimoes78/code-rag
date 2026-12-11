"""Local neural embeddings through FastEmbed (ONNX Runtime, no GPU or server needed)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"


def _normalise(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (matrix / norms).astype(np.float32)


class FastEmbedEmbedder:
    """Adapter + Strategy over ``fastembed.TextEmbedding``.

    The model is loaded lazily on first use, so building the application (and
    serving health checks) stays instant.
    """

    def __init__(self, model: str = DEFAULT_MODEL, cache_dir: Path | None = None, batch_size: int = 64) -> None:
        self._model_name = model
        self._cache_dir = cache_dir
        self._batch_size = batch_size
        self._model: Any = None
        self._dimension: int | None = None

    @property
    def name(self) -> str:
        return f"fastembed:{self._model_name}"

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            self._dimension = self._declared_dimension() or int(self.embed_query("dimension probe").shape[0])
        return self._dimension

    def _declared_dimension(self) -> int | None:
        """Reads the dimension from FastEmbed's model catalogue, without loading the model."""
        try:
            from fastembed import TextEmbedding
        except ImportError:  # pragma: no cover - depends on the environment
            return None
        for description in TextEmbedding.list_supported_models():
            if description.get("model") == self._model_name:
                return int(description["dim"])
        return None

    def _load(self) -> Any:
        if self._model is None:
            try:
                from fastembed import TextEmbedding
            except ImportError as error:  # pragma: no cover - depends on the environment
                raise RuntimeError("fastembed is not installed: pip install 'code-rag[fastembed]'") from error
            cache = str(self._cache_dir) if self._cache_dir else None
            self._model = TextEmbedding(model_name=self._model_name, cache_dir=cache)
        return self._model

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)
        vectors = list(self._load().passage_embed(list(texts), batch_size=self._batch_size))
        return _normalise(np.asarray(vectors, dtype=np.float32))

    def embed_query(self, text: str) -> np.ndarray:
        vector = next(iter(self._load().query_embed([text])))
        return _normalise(np.asarray([vector], dtype=np.float32))[0]
