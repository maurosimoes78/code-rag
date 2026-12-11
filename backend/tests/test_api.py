from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from code_rag.api.app import create_app
from code_rag.config import Settings
from code_rag.container import build_container
from code_rag.embedding.hashing import HashingEmbedder


@pytest.fixture
def client(sample_repo: Path) -> Iterator[TestClient]:
    settings = Settings(repo=sample_repo, embedder="hashing", chunker="python")
    app = create_app(settings, lambda s: build_container(s, embedder=HashingEmbedder()))
    with TestClient(app) as test_client:
        yield test_client


def wait_for_index(client: TestClient, timeout: float = 30.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = client.get("/api/index/status").json()
        if status["state"] in ("succeeded", "failed"):
            return status
        time.sleep(0.05)
    raise AssertionError("indexing did not finish")


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"


def test_index_then_search(client: TestClient) -> None:
    assert client.get("/api/index/status").json()["state"] == "idle"
    response = client.post("/api/index")
    assert response.status_code == 202

    status = wait_for_index(client)
    assert status["state"] == "succeeded"
    assert status["report"]["files_added"] == 8
    assert status["processed_files"] == status["total_files"] == 8

    stats = client.get("/api/stats").json()
    assert stats["files"] == 8 and stats["chunks"] == stats["vectors"] > 0
    assert stats["chunker"] == "python" and stats["vector_backend"] == "faiss"

    body = client.post("/api/search", json={"query": "shopping cart localStorage", "limit": 3}).json()
    assert body["hits"][0]["chunk"]["path"] == "web/src/cart.ts"
    assert body["hits"][0]["chunk"]["text"]
    assert body["took_ms"] >= 0


def test_search_validates_input(client: TestClient) -> None:
    assert client.post("/api/search", json={"query": ""}).status_code == 422
    assert client.post("/api/search", json={"query": "x", "limit": 1000}).status_code == 422


def test_concurrent_index_requests_conflict(client: TestClient) -> None:
    first = client.post("/api/index")
    second = client.post("/api/index")
    assert first.status_code == 202
    assert second.status_code in (202, 409)  # 202 only if the first run already finished
    wait_for_index(client)


def test_serves_the_built_frontend(sample_repo: Path, tmp_path: Path) -> None:
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("<html>code-rag</html>", encoding="utf-8")
    settings = Settings(repo=sample_repo, embedder="hashing", chunker="python", static_dir=static)
    app = create_app(settings, lambda s: build_container(s, embedder=HashingEmbedder()))
    with TestClient(app) as test_client:
        assert "code-rag" in test_client.get("/").text
        assert test_client.get("/api/health").status_code == 200
