from __future__ import annotations

import os
import shutil
from pathlib import Path

import numpy as np
import pytest

from code_rag.chunking.native_chunker import find_native_binary
from code_rag.embedding.hashing import HashingEmbedder

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_REPO = REPO_ROOT / "examples" / "sample-repo"


@pytest.fixture
def sample_repo(tmp_path: Path) -> Path:
    """A writable copy of the example repository."""
    target = tmp_path / "repo"
    shutil.copytree(SAMPLE_REPO, target)
    return target


@pytest.fixture(scope="session")
def native_binary() -> Path:
    """The native chunker; skipped when absent unless CODE_RAG_REQUIRE_NATIVE=1."""
    binary = find_native_binary()
    if binary is None:
        if os.environ.get("CODE_RAG_REQUIRE_NATIVE") == "1":
            pytest.fail("CODE_RAG_REQUIRE_NATIVE=1 but the native chunker was not found")
        pytest.skip("native code-chunker not built (set CODE_RAG_CHUNKER_BIN)")
    return binary


class CountingEmbedder(HashingEmbedder):
    """Test double that records how many texts were embedded."""

    def __init__(self) -> None:
        super().__init__(dimension=256)
        self.embedded: list[str] = []

    def embed_documents(self, texts):  # type: ignore[override]
        self.embedded.extend(texts)
        return super().embed_documents(texts)


@pytest.fixture
def counting_embedder() -> CountingEmbedder:
    return CountingEmbedder()


def unit(vector: list[float]) -> np.ndarray:
    array = np.asarray(vector, dtype=np.float32)
    return array / np.linalg.norm(array)
