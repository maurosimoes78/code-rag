from __future__ import annotations

from pathlib import Path

import pytest

from code_rag.chunking.spec import default_catalog
from code_rag.services.scanner import RepositoryScanner


def write(root: Path, relative: str, content: bytes | str = "x = 1\n") -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        content = content.encode()
    path.write_bytes(content)


def scan(root: Path, **kwargs: int) -> list[str]:
    return [f.source.path for f in RepositoryScanner(default_catalog(), **kwargs).scan(root)]


def test_finds_supported_files_with_their_language(tmp_path: Path) -> None:
    write(tmp_path, "a.py")
    write(tmp_path, "src/b.ts")
    write(tmp_path, "README.md")
    files = RepositoryScanner(default_catalog()).scan(tmp_path)
    assert [(f.source.path, f.source.language) for f in files] == [("a.py", "python"), ("src/b.ts", "typescript")]


def test_skips_ignored_directories_and_gitignore_matches(tmp_path: Path) -> None:
    write(tmp_path, ".gitignore", "generated/\n*_pb2.py\n")
    write(tmp_path, "keep.py")
    write(tmp_path, "node_modules/lib/index.js")
    write(tmp_path, ".code-rag/cache.py")
    write(tmp_path, "generated/out.py")
    write(tmp_path, "api_pb2.py")
    assert scan(tmp_path) == ["keep.py"]


def test_skips_binary_and_oversized_files(tmp_path: Path) -> None:
    write(tmp_path, "small.py")
    write(tmp_path, "binary.py", b"x = 1\0\0\0")
    write(tmp_path, "big.py", "x = 1\n" * 100)
    assert scan(tmp_path, max_file_bytes=100) == ["small.py"]


def test_rejects_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(NotADirectoryError):
        RepositoryScanner(default_catalog()).scan(tmp_path / "missing")
