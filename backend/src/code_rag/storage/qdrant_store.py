"""Vector store on Qdrant: embedded (local path / in-memory) or a remote server."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np

_NAMESPACE = uuid.UUID("6f1c63c4-5c4f-4b8e-9a53-3f2f7a1f9d10")


def point_id(chunk_id: str) -> str:
    """Qdrant accepts UUIDs or integers as point ids; derive a stable UUID."""
    return str(uuid.uuid5(_NAMESPACE, chunk_id))


class QdrantVectorStore:
    """Adapter + Strategy: a ``VectorStore`` backed by a Qdrant collection."""

    name = "qdrant"

    def __init__(self, client: Any, collection: str, dimension: int) -> None:
        from qdrant_client import models

        self._models = models
        self._client = client
        self._collection = collection
        self._dimension = dimension
        self._ensure_collection()

    @classmethod
    def connect(cls, location: str, collection: str, dimension: int) -> QdrantVectorStore:
        """``location`` is ``:memory:``, a URL (``http://host:6333``) or a local directory."""
        from qdrant_client import QdrantClient

        if location == ":memory:":
            client = QdrantClient(location=":memory:")
        elif location.startswith(("http://", "https://")):
            client = QdrantClient(url=location)
        else:
            client = QdrantClient(path=location)
        return cls(client, collection, dimension)

    def _ensure_collection(self) -> None:
        if not self._client.collection_exists(self._collection):
            self._client.create_collection(
                self._collection,
                vectors_config=self._models.VectorParams(
                    size=self._dimension, distance=self._models.Distance.COSINE
                ),
            )

    def upsert(self, ids: Sequence[str], vectors: np.ndarray) -> None:
        if len(ids) == 0:
            return
        points = [
            self._models.PointStruct(id=point_id(chunk_id), vector=vector.tolist(), payload={"chunk_id": chunk_id})
            for chunk_id, vector in zip(ids, vectors, strict=True)
        ]
        self._client.upsert(self._collection, points=points)

    def delete(self, ids: Iterable[str]) -> None:
        points = [point_id(chunk_id) for chunk_id in ids]
        if points:
            self._client.delete(self._collection, points_selector=self._models.PointIdsList(points=points))

    def search(self, vector: np.ndarray, limit: int) -> list[tuple[str, float]]:
        response = self._client.query_points(
            self._collection, query=vector.tolist(), limit=limit, with_payload=True
        )
        return [(point.payload["chunk_id"], float(point.score)) for point in response.points]

    def count(self) -> int:
        return int(self._client.count(self._collection, exact=True).count)

    def flush(self) -> None:
        """Qdrant persists every write itself."""

    def reset(self) -> None:
        self._client.delete_collection(self._collection)
        self._ensure_collection()
