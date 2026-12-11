"""The native and the Python chunkers must produce identical output."""

from __future__ import annotations

from pathlib import Path

import pytest

from code_rag.chunking.factory import ChunkerMode, create_chunker
from code_rag.chunking.native_chunker import NativeChunker
from code_rag.chunking.spec import default_catalog
from code_rag.chunking.treesitter_chunker import TreeSitterChunker
from code_rag.domain.models import SourceFile

from .conftest import REPO_ROOT


def _corpus() -> list[SourceFile]:
    """The example repository plus this project's own Python and C++ sources."""
    catalog = default_catalog()
    roots = [REPO_ROOT / "examples", REPO_ROOT / "backend" / "src", REPO_ROOT / "native"]
    files = []
    for root in roots:
        for path in sorted(root.rglob("*")):
            language = catalog.for_path(path)
            if path.is_file() and language and "_deps" not in path.parts:
                files.append(SourceFile(path.relative_to(REPO_ROOT).as_posix(), path, language.name))
    return files


@pytest.mark.parametrize("max_bytes", [120, 500, 1500, 4000])
def test_native_and_python_chunkers_agree(native_binary: Path, max_bytes: int) -> None:
    files = _corpus()
    assert len(files) > 20
    native = {r.path: r for r in NativeChunker(native_binary, max_bytes=max_bytes).chunk_files(files)}
    python = {r.path: r for r in TreeSitterChunker(max_bytes=max_bytes).chunk_files(files)}
    assert native.keys() == python.keys()
    for path in python:
        assert native[path] == python[path], path


def test_deeply_nested_expressions_do_not_overflow(native_binary: Path, tmp_path: Path) -> None:
    source = tmp_path / "deep.py"
    source.write_text("total = " + " + ".join(["1"] * 5000) + "\n\ndef f():\n    return total\n", encoding="utf-8")
    files = [SourceFile("deep.py", source, "python")]
    [native] = NativeChunker(native_binary).chunk_files(files)
    [python] = TreeSitterChunker().chunk_files(files)
    assert native.error is None and native == python
    assert [c.symbol for c in python.chunks] == ["", "f"]


def test_native_reports_errors_per_file(native_binary: Path, tmp_path: Path) -> None:
    good = tmp_path / "ok.py"
    good.write_text("def f():\n    pass\n", encoding="utf-8")
    files = [SourceFile("ok.py", good, "python"), SourceFile("missing.py", tmp_path / "missing.py", "python")]
    results = list(NativeChunker(native_binary).chunk_files(files))
    assert [r.path for r in results] == ["ok.py", "missing.py"]
    assert results[0].error is None and results[0].chunks[0].symbol == "f"
    assert results[1].error


def test_native_handles_non_ascii_paths(native_binary: Path, tmp_path: Path) -> None:
    folder = tmp_path / "código"
    folder.mkdir()
    source = folder / "função.py"
    source.write_text("def saudação():\n    return 'olá'\n", encoding="utf-8")
    [result] = NativeChunker(native_binary).chunk_files([SourceFile("código/função.py", source, "python")])
    assert result.error is None
    assert result.chunks[0].symbol == "saudação"


def test_factory_prefers_native_and_falls_back(native_binary: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert isinstance(create_chunker(ChunkerMode.AUTO, str(native_binary)), NativeChunker)
    assert isinstance(create_chunker(ChunkerMode.PYTHON, str(native_binary)), TreeSitterChunker)

    monkeypatch.delenv("CODE_RAG_CHUNKER_BIN", raising=False)
    monkeypatch.setenv("PATH", "")
    assert isinstance(create_chunker(ChunkerMode.AUTO), TreeSitterChunker)
    with pytest.raises(FileNotFoundError):
        create_chunker(ChunkerMode.NATIVE)
