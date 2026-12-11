"""Runtime configuration, read from ``CODE_RAG_*`` environment variables or a ``.env`` file."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from code_rag.chunking.factory import ChunkerMode
from code_rag.embedding import EmbedderKind
from code_rag.embedding.fastembed_embedder import DEFAULT_MODEL
from code_rag.storage import VectorBackend


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CODE_RAG_", env_file=".env", extra="ignore")

    repo: Path = Field(default=Path("."), description="Repository to index")
    index_dir: Path | None = Field(default=None, description="Index location (default: <repo>/.code-rag)")

    chunker: ChunkerMode = ChunkerMode.AUTO
    chunker_bin: str | None = None
    max_chunk_bytes: int | None = Field(default=None, gt=0)
    max_file_bytes: int = Field(default=1_000_000, gt=0)

    embedder: EmbedderKind = EmbedderKind.FASTEMBED
    embedding_model: str = DEFAULT_MODEL
    model_cache_dir: Path | None = None
    embed_batch_size: int = Field(default=64, gt=0)

    vector_backend: VectorBackend = VectorBackend.FAISS
    qdrant_location: str | None = None
    qdrant_collection: str | None = Field(default=None, description="Default: one collection per repository")

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    static_dir: Path | None = Field(default=None, description="Built frontend to serve at /")

    @property
    def repo_path(self) -> Path:
        return self.repo.expanduser().resolve()

    @property
    def index_path(self) -> Path:
        return (self.index_dir or self.repo_path / ".code-rag").expanduser().resolve()
