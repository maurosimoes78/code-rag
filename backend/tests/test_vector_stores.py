from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from code_rag.domain.ports import VectorStore
from code_rag.storage.faiss_store import FaissVectorStore

from .conftest import unit

DIMENSION = 4
IDS = ["a" * 40, "b" * 40, "c" * 40]
VECTORS = np.vstack([unit([1, 0, 0, 0]), unit([0, 1, 0, 0]), unit([1, 1, 0, 0])])


def faiss_store(tmp_path: Path) -> VectorStore:
    return FaissVectorStore(tmp_path, DIMENSION)


def qdrant_store(tmp_path: Path) -> VectorStore:
    pytest.importorskip("qdrant_client")
    from code_rag.storage.qdrant_store import QdrantVectorStore

    return QdrantVectorStore.connect(":memory:", "test", DIMENSION)


@pytest.fixture(params=[faiss_store, qdrant_store], ids=["faiss", "qdrant"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> VectorStore:
    factory: Callable[[Path], VectorStore] = request.param
    return factory(tmp_path)


def test_store_implements_the_port(store: VectorStore) -> None:
    assert isinstance(store, VectorStore)


def test_search_ranks_by_cosine_similarity(store: VectorStore) -> None:
    store.upsert(IDS, VECTORS)
    results = store.search(unit([1, 0.1, 0, 0]), 3)
    assert [chunk_id for chunk_id, _ in results] == [IDS[0], IDS[2], IDS[1]]
    assert results[0][1] == pytest.approx(0.995, abs=1e-3)


def test_upsert_replaces_and_delete_removes(store: VectorStore) -> None:
    store.upsert(IDS, VECTORS)
    store.upsert([IDS[0]], unit([0, 0, 1, 0]).reshape(1, -1))
    assert store.count() == 3
    assert store.search(unit([0, 0, 1, 0]), 1)[0][0] == IDS[0]

    store.delete([IDS[0], IDS[1]])
    assert store.count() == 1
    assert [chunk_id for chunk_id, _ in store.search(unit([1, 0, 0, 0]), 5)] == [IDS[2]]


def test_reset_empties_the_store(store: VectorStore) -> None:
    store.upsert(IDS, VECTORS)
    store.reset()
    assert store.count() == 0
    assert store.search(unit([1, 0, 0, 0]), 3) == []


def test_faiss_persists_across_instances(tmp_path: Path) -> None:
    first = FaissVectorStore(tmp_path, DIMENSION)
    first.upsert(IDS, VECTORS)
    first.flush()
    second = FaissVectorStore(tmp_path, DIMENSION)
    assert second.count() == 3
    assert second.search(unit([0, 1, 0, 0]), 1)[0][0] == IDS[1]


def test_faiss_ignores_an_index_of_another_dimension(tmp_path: Path) -> None:
    first = FaissVectorStore(tmp_path, DIMENSION)
    first.upsert(IDS, VECTORS)
    first.flush()
    assert FaissVectorStore(tmp_path, 8).count() == 0


def test_faiss_rejects_wrong_shapes(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        FaissVectorStore(tmp_path, DIMENSION).upsert(IDS, np.zeros((3, 2), dtype=np.float32))
