"""HTTP request and response models."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from code_rag.domain.models import IndexReport, SearchHit
from code_rag.services.jobs import IndexJobStatus


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=10, ge=1, le=100)
    language: str | None = None
    path_prefix: str | None = None


class ChunkOut(BaseModel):
    id: str
    path: str
    language: str
    kind: str
    symbol: str
    start_line: int
    end_line: int
    text: str


class HitOut(BaseModel):
    score: float
    chunk: ChunkOut

    @classmethod
    def from_hit(cls, hit: SearchHit) -> HitOut:
        c = hit.chunk
        return cls(score=round(hit.score, 4), chunk=ChunkOut(
            id=c.id, path=c.path, language=c.language, kind=c.kind, symbol=c.symbol,
            start_line=c.start_line, end_line=c.end_line, text=c.text,
        ))


class SearchResponse(BaseModel):
    query: str
    took_ms: float
    hits: list[HitOut]


class ReportOut(BaseModel):
    files_scanned: int
    files_added: int
    files_modified: int
    files_deleted: int
    files_unchanged: int
    files_failed: int
    chunks_embedded: int
    chunks_reused: int
    chunks_removed: int
    seconds: float
    errors: list[str]

    @classmethod
    def from_report(cls, report: IndexReport) -> ReportOut:
        return cls(**{name: getattr(report, name) for name in cls.model_fields})


class IndexStatusOut(BaseModel):
    state: str
    total_files: int
    processed_files: int
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None
    counts: dict[str, int]
    report: ReportOut | None

    @classmethod
    def from_status(cls, status: IndexJobStatus) -> IndexStatusOut:
        return cls(
            state=status.state, total_files=status.total_files, processed_files=status.processed_files,
            started_at=status.started_at, finished_at=status.finished_at, error=status.error,
            counts=status.counts,
            report=ReportOut.from_report(status.report) if status.report else None,
        )


class StatsOut(BaseModel):
    repository: str
    files: int
    chunks: int
    vectors: int
    languages: dict[str, int]
    chunker: str
    embedder: str
    vector_backend: str
