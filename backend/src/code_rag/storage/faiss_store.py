"""In-process vector store on FAISS (exact inner-product search over normalised vectors)."""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Iterable, Sequence
from pathlib import Path

import faiss
import numpy as np

_INDEX_FILE = "vectors.faiss"
_IDS_FILE = "vector_ids.json"


def numeric_id(chunk_id: str) -> int:
    """FAISS needs int64 keys: the first 60 bits of the hexadecimal chunk id."""
    return int(chunk_id[:15], 16)


class FaissVectorStore:
    """Strategy: a ``VectorStore`` persisted as two files in ``directory``."""

    name = "faiss"

    def __init__(self, directory: Path, dimension: int) -> None:
        self._directory = directory
        self._dimension = dimension
        self._lock = threading.RLock()
        self._index, self._ids = self._load()

    def _new_index(self) -> faiss.Index:
        return faiss.IndexIDMap2(faiss.IndexFlatIP(self._dimension))

    def _load(self) -> tuple[faiss.Index, dict[int, str]]:
        index_path = self._directory / _INDEX_FILE
        ids_path = self._directory / _IDS_FILE
        if index_path.is_file() and ids_path.is_file():
            index = faiss.read_index(str(index_path))
            if index.d == self._dimension:
                ids = {int(key): value for key, value in json.loads(ids_path.read_text("utf-8")).items()}
                return index, ids
        return self._new_index(), {}

    def upsert(self, ids: Sequence[str], vectors: np.ndarray) -> None:
        if len(ids) == 0:
            return
        if vectors.shape != (len(ids), self._dimension):
            raise ValueError(f"expected vectors of shape ({len(ids)}, {self._dimension}), got {vectors.shape}")
        keys = np.fromiter((numeric_id(i) for i in ids), dtype=np.int64, count=len(ids))
        with self._lock:
            self._index.remove_ids(keys)
            self._index.add_with_ids(np.ascontiguousarray(vectors, dtype=np.float32), keys)
            self._ids.update(zip(keys.tolist(), ids, strict=True))

    def delete(self, ids: Iterable[str]) -> None:
        keys = [numeric_id(i) for i in ids]
        if not keys:
            return
        with self._lock:
            self._index.remove_ids(np.asarray(keys, dtype=np.int64))
            for key in keys:
                self._ids.pop(key, None)

    def search(self, vector: np.ndarray, limit: int) -> list[tuple[str, float]]:
        with self._lock:
            if self._index.ntotal == 0:
                return []
            query = np.ascontiguousarray(vector.reshape(1, -1), dtype=np.float32)
            scores, keys = self._index.search(query, min(limit, self._index.ntotal))
            return [
                (self._ids[int(key)], float(score))
                for key, score in zip(keys[0], scores[0], strict=True)
                if key != -1 and int(key) in self._ids
            ]

    def count(self) -> int:
        with self._lock:
            return int(self._index.ntotal)

    def flush(self) -> None:
        """Writes both files atomically (write to a temporary file, then rename)."""
        with self._lock:
            self._directory.mkdir(parents=True, exist_ok=True)
            index_tmp = self._directory / f"{_INDEX_FILE}.tmp"
            ids_tmp = self._directory / f"{_IDS_FILE}.tmp"
            faiss.write_index(self._index, str(index_tmp))
            ids_tmp.write_text(json.dumps({str(k): v for k, v in self._ids.items()}), "utf-8")
            os.replace(index_tmp, self._directory / _INDEX_FILE)
            os.replace(ids_tmp, self._directory / _IDS_FILE)

    def reset(self) -> None:
        with self._lock:
            self._index, self._ids = self._new_index(), {}
