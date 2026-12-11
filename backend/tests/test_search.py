from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from code_rag.config import Settings
from code_rag.container import Container, build_container
from code_rag.domain.models import SearchQuery
from code_rag.embedding.hashing import HashingEmbedder, tokenize
from code_rag.services.search import SearchService


@pytest.fixture
def indexed(sample_repo: Path) -> Iterator[Container]:
    container = build_container(Settings(repo=sample_repo, embedder="hashing", chunker="python"),
                                embedder=HashingEmbedder())
    container.indexing.index(sample_repo)
    yield container
    container.close()


@pytest.mark.parametrize(
    ("query", "path", "symbol"),
    [
        ("reserve units of stock and reorder when low", "inventory/service.py", "InventoryService"),
        ("volume discount tiers", "inventory/pricing.py", "volume_discount"),
        ("least recently used cache eviction", "engine/lru_cache.hpp", "engine.LruCache"),
        ("graceful shutdown on signal", "server/main.go", "Run"),
        ("invoice VAT total", "billing/InvoiceCalculator.java", "InvoiceCalculator"),
    ],
)
def test_finds_the_relevant_chunk(indexed: Container, query: str, path: str, symbol: str) -> None:
    hits = indexed.search.search(SearchQuery(query, limit=3))
    assert any(hit.chunk.path == path and hit.chunk.symbol == symbol for hit in hits), [
        (h.chunk.path, h.chunk.symbol) for h in hits
    ]


def test_scores_are_sorted(indexed: Container) -> None:
    scores = [hit.score for hit in indexed.search.search(SearchQuery("cart total price", limit=10))]
    assert scores == sorted(scores, reverse=True)


def test_language_and_path_filters(indexed: Container) -> None:
    hits = indexed.search.search(SearchQuery("total", limit=5, language="java"))
    assert hits and all(hit.chunk.language == "java" for hit in hits)
    hits = indexed.search.search(SearchQuery("total", limit=5, path_prefix="web/"))
    assert hits and all(hit.chunk.path.startswith("web/") for hit in hits)


def test_filters_widen_the_candidate_set_until_enough_hits(indexed: Container) -> None:
    narrow = SearchService(indexed.embedder, indexed.vectors, indexed.chunks, overfetch=1)
    hits = narrow.search(SearchQuery("shopping cart", limit=2, path_prefix="billing/"))
    assert len(hits) == 2
    assert all(hit.chunk.path.startswith("billing/") for hit in hits)


def test_blank_query_returns_nothing(indexed: Container) -> None:
    assert indexed.search.search(SearchQuery("   ")) == []


def test_tokenizer_splits_identifiers() -> None:
    assert tokenize("parseHTTPResponse max_retries") == [
        "parsehttpresponse", "parse", "http", "response", "max_retries", "max", "retries",
    ]
