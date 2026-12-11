"""Command line interface: ``code-rag index | search | serve | chunk``."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from code_rag.chunking import ChunkerMode, create_chunker, default_catalog
from code_rag.config import Settings
from code_rag.container import build_container
from code_rag.domain.models import SearchQuery, SourceFile
from code_rag.embedding import EmbedderKind
from code_rag.storage import VectorBackend


def _settings(args: argparse.Namespace) -> Settings:
    """Command-line flags override the environment."""
    overrides: dict[str, Any] = {"repo": Path(args.repo)}
    for name in ("chunker", "embedder", "vector_backend", "index_dir"):
        value = getattr(args, name, None)
        if value is not None:
            overrides[name] = value
    return Settings(**overrides)


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--repo", default=".", help="repository to index (default: current directory)")
    parser.add_argument("--index-dir", type=Path, help="index location (default: <repo>/.code-rag)")
    parser.add_argument("--chunker", type=ChunkerMode, choices=list(ChunkerMode))
    parser.add_argument("--embedder", type=EmbedderKind, choices=list(EmbedderKind))
    parser.add_argument("--vector-backend", type=VectorBackend, choices=list(VectorBackend))


def _index(args: argparse.Namespace) -> int:
    container = build_container(_settings(args))
    try:
        report = container.indexing.index(container.settings.repo_path)
    finally:
        container.close()
    print(json.dumps(asdict(report), indent=2))
    return 1 if report.files_failed else 0


def _search(args: argparse.Namespace) -> int:
    container = build_container(_settings(args))
    try:
        hits = container.search.search(SearchQuery(args.query, args.limit, args.language))
    finally:
        container.close()
    for hit in hits:
        chunk = hit.chunk
        print(f"{hit.score:.3f}  {chunk.path}:{chunk.start_line}-{chunk.end_line}  {chunk.kind} {chunk.symbol}")
    return 0


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    from code_rag.api.app import create_app

    settings = _settings(args)
    if args.static_dir:
        settings.static_dir = Path(args.static_dir)
    uvicorn.run(create_app(settings), host=args.host, port=args.port)
    return 0


def _chunk(args: argparse.Namespace) -> int:
    """Prints the chunks of the given files; handy to inspect the chunker."""
    catalog = default_catalog()
    chunker = create_chunker(args.chunker or ChunkerMode.AUTO, max_bytes=args.max_bytes)
    files = []
    for name in args.files:
        language = catalog.for_path(name)
        if language is None:
            print(f"skipping {name}: unsupported language", file=sys.stderr)
            continue
        files.append(SourceFile(Path(name).as_posix(), Path(name).resolve(), language.name))
    for result in chunker.chunk_files(files):
        print(json.dumps(asdict(result), ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="code-rag", description="Local semantic search over source code")
    parser.add_argument("-v", "--verbose", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)

    index = commands.add_parser("index", help="incrementally index a repository")
    _add_common(index)
    index.set_defaults(handler=_index)

    search = commands.add_parser("search", help="search the index")
    _add_common(search)
    search.add_argument("query")
    search.add_argument("-k", "--limit", type=int, default=10)
    search.add_argument("--language")
    search.set_defaults(handler=_search)

    serve = commands.add_parser("serve", help="run the HTTP API (and the UI, if built)")
    _add_common(serve)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--static-dir", help="directory of the built frontend")
    serve.set_defaults(handler=_serve)

    chunk = commands.add_parser("chunk", help="print the chunks of some files as JSON Lines")
    chunk.add_argument("files", nargs="+")
    chunk.add_argument("--chunker", type=ChunkerMode, choices=list(ChunkerMode))
    chunk.add_argument("--max-bytes", type=int)
    chunk.set_defaults(handler=_chunk)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    return int(args.handler(args))


if __name__ == "__main__":
    sys.exit(main())
