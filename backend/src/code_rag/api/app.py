"""FastAPI application factory."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from code_rag import __version__
from code_rag.api.schemas import HitOut, IndexStatusOut, SearchRequest, SearchResponse, StatsOut
from code_rag.config import Settings
from code_rag.container import Container, build_container
from code_rag.domain.models import SearchQuery


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]

router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/stats", response_model=StatsOut)
def stats(container: ContainerDep) -> StatsOut:
    return StatsOut(**container.stats())


@router.post("/search", response_model=SearchResponse)
def search(body: SearchRequest, container: ContainerDep) -> SearchResponse:
    started = time.perf_counter()
    hits = container.search.search(
        SearchQuery(body.query, body.limit, body.language or None, body.path_prefix or None)
    )
    took_ms = round((time.perf_counter() - started) * 1000, 2)
    return SearchResponse(query=body.query, took_ms=took_ms, hits=[HitOut.from_hit(hit) for hit in hits])


@router.post("/index", response_model=IndexStatusOut, status_code=status.HTTP_202_ACCEPTED)
def start_index(response: Response, container: ContainerDep) -> IndexStatusOut:
    """Starts an incremental re-index of the configured repository in the background."""
    if not container.jobs.start():
        response.status_code = status.HTTP_409_CONFLICT
    return IndexStatusOut.from_status(container.jobs.status())


@router.get("/index/status", response_model=IndexStatusOut)
def index_status(container: ContainerDep) -> IndexStatusOut:
    return IndexStatusOut.from_status(container.jobs.status())


def create_app(settings: Settings | None = None,
               container_factory: Callable[[Settings], Container] = build_container) -> FastAPI:
    """Builds the app; the container factory is injectable for tests."""
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.container = container_factory(settings)
        try:
            yield
        finally:
            app.state.container.close()

    app = FastAPI(title="code-rag", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.include_router(router)
    if settings.static_dir and settings.static_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="frontend")
    return app
