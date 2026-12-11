from __future__ import annotations

import os
from pathlib import Path

import pytest

from code_rag.chunking.treesitter_chunker import TreeSitterChunker
from code_rag.config import Settings
from code_rag.container import Container, build_container
from code_rag.domain.models import SearchQuery
from code_rag.embedding.hashing import HashingEmbedder

from .conftest import CountingEmbedder


def make_container(repo: Path, embedder: HashingEmbedder, **overrides: object) -> Container:
    settings = Settings(repo=repo, embedder="hashing", chunker="python", **overrides)
    return build_container(settings, embedder=embedder)


def touch_later(path: Path) -> None:
    """Moves the mtime forward so the change is visible on coarse file systems."""
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))


@pytest.fixture
def container(sample_repo: Path, counting_embedder: CountingEmbedder) -> Container:
    built = make_container(sample_repo, counting_embedder)
    yield built
    built.close()


def test_first_run_indexes_every_file(container: Container, counting_embedder: CountingEmbedder) -> None:
    report = container.indexing.index(container.settings.repo_path)
    assert report.files_scanned == 8
    assert report.files_added == 8
    assert report.files_failed == 0
    assert report.chunks_embedded == container.chunks.count() == container.vectors.count()
    assert len(counting_embedder.embedded) == report.chunks_embedded
    assert set(container.chunks.languages()) == {"python", "typescript", "javascript", "cpp", "go", "java"}


def test_second_run_without_changes_embeds_nothing(container: Container,
                                                   counting_embedder: CountingEmbedder) -> None:
    container.indexing.index(container.settings.repo_path)
    counting_embedder.embedded.clear()
    report = container.indexing.index(container.settings.repo_path)
    assert report.files_unchanged == 8
    assert report.chunks_embedded == 0
    assert counting_embedder.embedded == []


def test_editing_a_file_only_embeds_the_new_chunks(container: Container, sample_repo: Path,
                                                   counting_embedder: CountingEmbedder) -> None:
    container.indexing.index(sample_repo)
    before = container.chunks.count()
    counting_embedder.embedded.clear()

    pricing = sample_repo / "inventory" / "pricing.py"
    original = pricing.read_text("utf-8")
    pricing.write_text(
        '"""Discount rules."""\n\n\ndef loyalty_bonus(points: int) -> int:\n    return points // 100\n\n'
        + original.split("\n", 1)[1],
        encoding="utf-8",
    )
    touch_later(pricing)
    report = container.indexing.index(sample_repo)

    assert report.files_modified == 1 and report.files_unchanged == 7
    # The old module chunk (docstring + imports) is replaced by two module chunks
    # around the new function; the three moved functions keep their vectors.
    assert report.chunks_embedded == 3
    assert report.chunks_reused == 3
    assert report.chunks_removed == 1
    assert container.chunks.count() == before + 2
    assert len(counting_embedder.embedded) == 3
    moved = [c for c in container.chunks.get_many(list(container.chunks.ids_for_path("inventory/pricing.py"))).values()
             if c.symbol == "volume_discount"]
    assert moved[0].start_line == 13  # line numbers follow the edit


def test_deleting_a_file_removes_its_chunks(container: Container, sample_repo: Path) -> None:
    container.indexing.index(sample_repo)
    removed_ids = container.chunks.ids_for_path("server/main.go")
    assert removed_ids

    (sample_repo / "server" / "main.go").unlink()
    report = container.indexing.index(sample_repo)

    assert report.files_deleted == 1
    assert report.chunks_removed == len(removed_ids)
    assert container.chunks.ids_for_path("server/main.go") == set()
    assert container.vectors.count() == container.chunks.count()


def test_index_survives_a_restart(sample_repo: Path, counting_embedder: CountingEmbedder) -> None:
    first = make_container(sample_repo, counting_embedder)
    first.indexing.index(sample_repo)
    vectors = first.vectors.count()
    first.close()

    second = make_container(sample_repo, CountingEmbedder())
    try:
        assert second.vectors.count() == vectors
        report = second.indexing.index(sample_repo)
        assert report.chunks_embedded == 0
        assert second.search.search(SearchQuery("token bucket rate limiter", 1))[0].chunk.path == \
            "engine/rate_limiter.cpp"
    finally:
        second.close()


def test_switching_embedder_rebuilds_the_index(sample_repo: Path) -> None:
    first = make_container(sample_repo, HashingEmbedder(dimension=128))
    first.indexing.index(sample_repo)
    first.close()

    second = make_container(sample_repo, HashingEmbedder(dimension=64))
    try:
        report = second.indexing.index(sample_repo)
        assert report.files_added == 8
        assert second.vectors.count() == second.chunks.count()
    finally:
        second.close()


def test_renaming_a_class_re_embeds_its_methods(container: Container, sample_repo: Path,
                                                counting_embedder: CountingEmbedder) -> None:
    container.indexing.index(sample_repo)
    counting_embedder.embedded.clear()
    service = sample_repo / "inventory" / "service.py"
    service.write_text(service.read_text("utf-8").replace("class InventoryService:", "class StockService:"),
                       encoding="utf-8")
    touch_later(service)
    report = container.indexing.index(sample_repo)
    # The class is larger than the chunk limit, so its methods are separate chunks
    # whose symbols (and therefore vectors) change with the class name.
    assert report.chunks_embedded >= 5
    assert any(text.startswith("python function StockService.reserve") for text in counting_embedder.embedded)


def test_a_failed_run_invalidates_the_index(sample_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    embedder = CountingEmbedder()
    container = make_container(sample_repo, embedder)
    try:
        container.indexing.index(sample_repo)
        pricing = sample_repo / "inventory" / "pricing.py"
        pricing.write_text(pricing.read_text("utf-8") + "\n\ndef extra():\n    return 1\n", encoding="utf-8")
        touch_later(pricing)

        def broken(texts):  # type: ignore[no-untyped-def]
            raise RuntimeError("embedding backend crashed")

        monkeypatch.setattr(embedder, "embed_documents", broken)
        with pytest.raises(RuntimeError):
            container.indexing.index(sample_repo)
        monkeypatch.undo()

        # SQLite rolled back while vectors were already touched: everything is rebuilt.
        report = container.indexing.index(sample_repo)
        assert report.files_added == 8
        assert container.vectors.count() == container.chunks.count()
    finally:
        container.close()


def test_changing_the_chunk_size_rechunks_every_file(sample_repo: Path) -> None:
    first = make_container(sample_repo, HashingEmbedder())
    first.indexing.index(sample_repo)
    first.close()

    second = make_container(sample_repo, HashingEmbedder(), max_chunk_bytes=300)
    try:
        assert second.indexing.index(sample_repo).files_added == 8
    finally:
        second.close()


def test_chunker_failures_are_reported_and_retried(sample_repo: Path, counting_embedder: CountingEmbedder,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    container = make_container(sample_repo, counting_embedder)
    real = TreeSitterChunker.chunk_source

    def failing(self: TreeSitterChunker, data: bytes, language: str):  # type: ignore[no-untyped-def]
        if language == "go":
            raise ValueError("boom")
        return real(self, data, language)

    try:
        monkeypatch.setattr(TreeSitterChunker, "chunk_source", failing)
        report = container.indexing.index(sample_repo)
        assert report.files_failed == 1
        assert report.errors == ["server/main.go: boom"]

        monkeypatch.setattr(TreeSitterChunker, "chunk_source", real)
        report = container.indexing.index(sample_repo)
        assert report.files_added == 1 and report.files_failed == 0
    finally:
        container.close()
