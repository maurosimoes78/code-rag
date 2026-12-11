from __future__ import annotations

from pathlib import Path

import pytest

from code_rag.chunking.spec import default_catalog
from code_rag.chunking.treesitter_chunker import SourceText, TreeSitterChunker
from code_rag.domain.models import RawChunk, SourceFile

from .conftest import SAMPLE_REPO

PYTHON_MODULE = (
    "import os\n"
    "\n"
    "# Greets people.\n"
    "class Greeter:\n"
    "    def __init__(self, name):\n"
    "        self.name = name\n"
    "\n"
    "    def greet(self):\n"
    '        return f"hello {self.name}"\n'
    "\n"
    "\n"
    "@cache\n"
    "def helper(x):\n"
    "    return x * 2\n"
    "\n"
    "print(helper(2))\n"
)


def chunk(language: str, source: str, max_bytes: int = 1500) -> list[RawChunk]:
    return TreeSitterChunker(max_bytes=max_bytes).chunk_source(source.encode(), language)


def by_symbol(chunks: list[RawChunk], symbol: str) -> RawChunk | None:
    return next((c for c in chunks if c.symbol == symbol), None)


def test_small_class_is_one_chunk_with_its_leading_comment() -> None:
    greeter = by_symbol(chunk("python", PYTHON_MODULE), "Greeter")
    assert greeter is not None
    assert (greeter.kind, greeter.start_line, greeter.end_line) == ("class", 3, 9)
    assert greeter.text.startswith("# Greets people.\nclass Greeter:")


def test_decorated_function_keeps_decorator_and_inner_kind() -> None:
    helper = by_symbol(chunk("python", PYTHON_MODULE), "helper")
    assert helper is not None
    assert (helper.kind, helper.start_line, helper.end_line) == ("function", 12, 14)


def test_top_level_statements_become_module_chunks() -> None:
    modules = [c.text for c in chunk("python", PYTHON_MODULE) if c.kind == "module"]
    assert modules == ["import os", "print(helper(2))"]


def test_oversized_class_is_expanded_into_header_and_methods() -> None:
    chunks = chunk("python", PYTHON_MODULE, max_bytes=60)
    header = by_symbol(chunks, "Greeter")
    assert header is not None and header.text == "# Greets people.\nclass Greeter:"
    init = by_symbol(chunks, "Greeter.__init__")
    assert init is not None
    assert init.text == "    def __init__(self, name):\n        self.name = name"
    assert by_symbol(chunks, "Greeter.greet") is not None


def test_definition_without_nested_definitions_is_never_cut() -> None:
    body = "".join(f"    total += {i}\n" for i in range(200))
    source = f"def long_function():\n    total = 0\n{body}    return total\n"
    chunks = chunk("python", source, max_bytes=100)
    assert [(c.symbol, c.start_line, c.end_line) for c in chunks] == [("long_function", 1, 203)]


def test_long_module_code_is_split_only_between_statements() -> None:
    source = "".join(f"value_{i} = compute({i})\n" for i in range(40))
    chunks = chunk("python", source, max_bytes=200)
    assert len(chunks) > 1
    expected_start = 1
    for c in chunks:
        assert c.kind == "module"
        assert c.start_line == expected_start
        expected_start = c.end_line + 1
    assert expected_start == 41


def test_cpp_qualified_names_and_forward_declarations() -> None:
    source = (
        "namespace geo {\n"
        "class Shape;\n"
        "struct Point { double x; double y; };\n"
        "double Point::length() const { return 0.0; }\n"
        "}  // namespace geo\n"
    )
    chunks = chunk("cpp", source, max_bytes=40)
    assert by_symbol(chunks, "geo.Point") is not None
    assert by_symbol(chunks, "geo.Point::length") is not None
    assert by_symbol(chunks, "geo.Shape") is None
    header = by_symbol(chunks, "geo")
    assert header is not None and (header.kind, header.text) == ("namespace", "namespace geo {\nclass Shape;")


def test_namespaces_are_always_expanded() -> None:
    chunks = chunk("cpp", "namespace util {\nint one() { return 1; }\n}\n")
    assert [(c.kind, c.symbol, c.text) for c in chunks] == [
        ("namespace", "util", "namespace util {"),
        ("function", "util.one", "int one() { return 1; }"),
    ]


def test_wrappers_keep_their_prefix_and_doc_comment() -> None:
    [box] = chunk("cpp", "// A box.\ntemplate <typename T>\nclass Box { T value; };\n")
    assert (box.symbol, box.start_line) == ("Box", 1)
    [add] = chunk("javascript", "/** Adds. */\nexport function add(a, b) {\n  return a + b;\n}\n")
    assert add.text.startswith("/** Adds. */\nexport function")


@pytest.mark.parametrize(
    ("language", "source", "symbol", "kind"),
    [
        ("javascript", "export function add(a, b) {\n  return a + b;\n}\n", "add", "function"),
        ("typescript", "interface User {\n  id: number;\n}\n", "User", "interface"),
        ("typescript", "enum Color { Red }\n", "Color", "enum"),
        ("go", "package main\n\ntype Server struct{}\n", "Server", "type"),
        ("go", "package main\n\nfunc (s *Server) Run() error {\n\treturn nil\n}\n", "Run", "method"),
        ("java", "class App {\n  App() {}\n  void run() {}\n}\n", "App", "class"),
    ],
)
def test_definitions_of_every_language(language: str, source: str, symbol: str, kind: str) -> None:
    found = by_symbol(chunk(language, source), symbol)
    assert found is not None and found.kind == kind


def test_empty_source_has_no_chunks() -> None:
    assert chunk("python", "") == []


def test_crlf_and_lf_produce_the_same_chunks() -> None:
    assert chunk("python", PYTHON_MODULE) == chunk("python", PYTHON_MODULE.replace("\n", "\r\n"))


def test_source_text_sizes_and_content() -> None:
    text = SourceText(b"a\r\nbb\n  \n}")
    assert text.lines == [b"a", b"bb", b"  ", b"}"]
    assert text.size(0, 1) == 5
    assert text.is_blank(2)
    assert not text.has_content(2, 3)


def _sample_files() -> list[SourceFile]:
    catalog = default_catalog()
    files = []
    for path in sorted(SAMPLE_REPO.rglob("*")):
        language = catalog.for_path(path)
        if path.is_file() and language:
            files.append(SourceFile(path.relative_to(SAMPLE_REPO).as_posix(), path, language.name))
    return files


@pytest.mark.parametrize("max_bytes", [150, 400, 1500])
def test_chunks_are_exact_slices_of_the_sample_files(max_bytes: int) -> None:
    for result in TreeSitterChunker(max_bytes=max_bytes).chunk_files(_sample_files()):
        assert result.error is None, result.path
        assert result.chunks, result.path
        lines = Path(SAMPLE_REPO, result.path).read_text("utf-8").split("\n")
        for c in result.chunks:
            assert c.text == "\n".join(lines[c.start_line - 1 : c.end_line])


def test_unreadable_file_is_reported_not_raised(tmp_path: Path) -> None:
    missing = SourceFile("gone.py", tmp_path / "gone.py", "python")
    [result] = TreeSitterChunker().chunk_files([missing])
    assert result.error and not result.chunks
