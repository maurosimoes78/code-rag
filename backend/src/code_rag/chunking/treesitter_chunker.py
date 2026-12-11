"""Pure-Python chunking strategy built on the ``tree-sitter`` bindings.

It is the fallback for environments where the native ``code-chunker`` binary
is not available, and it implements exactly the same algorithm as
``native/src/syntax_chunker.cpp`` (a parity test keeps them in lockstep).
"""

from __future__ import annotations

import dataclasses
import importlib
import re
from collections.abc import Callable, Iterator, Sequence
from functools import cache

from tree_sitter import Language, Node, Parser

from code_rag.chunking.spec import ChunkingRules, LanguageCatalog, LanguageSpec, default_catalog
from code_rag.domain.models import FileChunks, RawChunk, SourceFile

# Registry: language name -> (module, attribute) of the grammar wheel.
_GRAMMARS: dict[str, tuple[str, str]] = {
    "python": ("tree_sitter_python", "language"),
    "javascript": ("tree_sitter_javascript", "language"),
    "typescript": ("tree_sitter_typescript", "language_typescript"),
    "cpp": ("tree_sitter_cpp", "language"),
    "go": ("tree_sitter_go", "language"),
    "java": ("tree_sitter_java", "language"),
}

_CONTENT = re.compile(rb"[A-Za-z0-9_\x80-\xff]")
_SPACE = b" \t\f\v\r"


@cache
def load_grammar(name: str) -> Language:
    module_name, attribute = _GRAMMARS[name]
    factory: Callable[[], object] = getattr(importlib.import_module(module_name), attribute)
    return Language(factory())


class SourceText:
    """Line view of a buffer; mirrors ``codechunker::SourceText``."""

    def __init__(self, data: bytes) -> None:
        self.lines = [line[:-1] if line.endswith(b"\r") else line for line in data.split(b"\n")]
        self._prefix = [0]
        for line in self.lines:
            self._prefix.append(self._prefix[-1] + len(line) + 1)

    def size(self, first: int, last: int) -> int:
        return self._prefix[last + 1] - self._prefix[first]

    def text(self, first: int, last: int) -> str:
        return b"\n".join(self.lines[first : last + 1]).decode("utf-8", errors="replace")

    def is_blank(self, index: int) -> bool:
        return not self.lines[index].strip(_SPACE)

    def has_content(self, first: int, last: int) -> bool:
        return any(_CONTENT.search(self.lines[i]) for i in range(first, last + 1))

    def starts_line(self, index: int, column: int) -> bool:
        return not self.lines[index][:column].strip(_SPACE)


class _ChunkBuilder:
    def __init__(self, data: bytes, language: LanguageSpec, rules: ChunkingRules) -> None:
        self._data = data
        self._text = SourceText(data)
        self._language = language
        self._rules = rules
        self._chunks: list[RawChunk] = []

    def build(self, root: Node) -> list[RawChunk]:
        self._expand(root, 0, len(self._text.lines) - 1, "", "module", is_root=True)
        self._chunks.sort(key=lambda c: (c.start_line, c.end_line, c.kind, c.symbol))
        return self._chunks

    def _is_definition(self, node: Node) -> bool:
        if node.type not in self._language.definitions:
            return False
        return node.type not in self._language.require_body or node.child_by_field_name("body") is not None

    def _definitions_in(self, node: Node) -> list[Node]:
        """Definitions reachable from ``node`` without crossing another definition,
        in source order. Iterative, so deeply nested expressions cannot overflow."""
        found: list[Node] = []
        stack = list(reversed(node.named_children))
        while stack:
            child = stack.pop()
            if self._is_definition(child):
                found.append(child)
            else:
                stack.extend(reversed(child.named_children))
        return found

    def _owner(self, node: Node) -> Node:
        kind = self._language.definitions[node.type]
        if kind.startswith("@"):
            inner = node.child_by_field_name(kind[1:])
            if inner is not None:
                return inner
        return node

    def _kind_of(self, node: Node) -> str:
        kind = self._language.definitions[node.type]
        if not kind.startswith("@"):
            return kind
        inner = node.child_by_field_name(kind[1:])
        if inner is None:
            return "definition"
        return self._language.definitions.get(inner.type, "definition")

    def _node_text(self, node: Node) -> str:
        return self._data[node.start_byte : node.end_byte].decode("utf-8", errors="replace")

    def _resolve_name(self, node: Node, depth: int = 0) -> str:
        if depth > 8:
            return ""
        for field_name in self._rules.name_fields:
            child = node.child_by_field_name(field_name)
            if child is None:
                continue
            if child.type in self._rules.name_types:
                return self._node_text(child)
            resolved = self._resolve_name(child, depth + 1)
            if resolved:
                return resolved
        children = node.named_children
        if not children:
            return ""
        if children[0].type in self._rules.name_types:
            return self._node_text(children[0])
        return self._resolve_name(children[0], depth + 1)

    def _anchor(self, node: Node) -> Node:
        """The outermost wrapper (export/template) around a definition, or the definition itself."""
        parent = node.parent
        while parent is not None and parent.type in self._rules.wrapper_types:
            node, parent = parent, parent.parent
        return node

    def _definition_range(self, definition: Node) -> tuple[int, int]:
        node = self._anchor(definition)
        first, last = node.start_point[0], node.end_point[0]
        if node.end_point[1] == 0 and last > first:
            last -= 1
        sibling = node.prev_named_sibling
        while (
            sibling is not None
            and sibling.type in self._rules.comment_types
            and sibling.end_point[0] + 1 >= first
        ):
            row, column = sibling.start_point
            if not self._text.starts_line(row, column):
                break
            first = min(first, row)
            sibling = sibling.prev_named_sibling
        return first, last

    @staticmethod
    def _safe_lines(node: Node) -> set[int]:
        lines: set[int] = set()
        for child in node.named_children:
            lines.add(child.start_point[0])
            lines.update(grandchild.start_point[0] for grandchild in child.named_children)
        return lines

    def _emit(self, kind: str, symbol: str, first: int, last: int) -> None:
        self._chunks.append(RawChunk(kind, symbol, first + 1, last + 1, self._text.text(first, last)))

    def _expand(self, container: Node, first: int, last: int, scope: str, kind: str, is_root: bool) -> None:
        covered = [False] * (last - first + 1)
        for definition in self._definitions_in(container):
            def_first, def_last = self._definition_range(definition)
            def_first, def_last = max(def_first, first), min(def_last, last)
            if def_first > def_last:
                continue
            name = self._resolve_name(definition) or "<anonymous>"
            symbol = f"{scope}.{name}" if scope else name
            def_kind = self._kind_of(definition)
            body_owner = self._owner(definition)
            too_big = (
                self._text.size(def_first, def_last) > self._rules.max_bytes
                or definition.type in self._rules.always_expand
            )
            if too_big and self._definitions_in(body_owner):
                self._expand(body_owner, def_first, def_last, symbol, def_kind, is_root=False)
            else:
                self._emit(def_kind, symbol, def_first, def_last)
            for line in range(def_first, def_last + 1):
                covered[line - first] = True

        safe = self._safe_lines(container)
        line = first
        while line <= last:
            if covered[line - first]:
                line += 1
                continue
            run_last = line
            while run_last + 1 <= last and not covered[run_last + 1 - first]:
                run_last += 1
            self._emit_run(line, run_last, first, safe, scope, kind, is_root)
            line = run_last + 1

    def _emit_run(
        self, first: int, last: int, container_first: int, safe: set[int], scope: str, kind: str, is_root: bool
    ) -> None:
        for piece_first, piece_last in self._split(first, last, safe):
            begin, end = piece_first, piece_last
            while begin <= end and self._text.is_blank(begin):
                begin += 1
            while end > begin and self._text.is_blank(end):
                end -= 1
            if begin > end or not self._text.has_content(begin, end):
                continue
            if is_root:
                self._emit("module", "", begin, end)
            elif begin == container_first:
                self._emit(kind, scope, begin, end)
            else:
                self._emit("fragment", scope, begin, end)

    def _split(self, first: int, last: int, safe: set[int]) -> list[tuple[int, int]]:
        pieces: list[tuple[int, int]] = []
        start = first
        last_safe: int | None = None
        for line in range(first, last + 1):
            if line > start and line in safe:
                last_safe = line
            if self._text.size(start, line) > self._rules.max_bytes and last_safe is not None:
                pieces.append((start, last_safe - 1))
                start = last_safe
                last_safe = None
                for candidate in range(start + 1, line + 1):
                    if candidate in safe:
                        last_safe = candidate
        pieces.append((start, last))
        return pieces


class TreeSitterChunker:
    """Strategy: chunks files in-process with the Python Tree-sitter bindings."""

    name = "python"

    def __init__(self, catalog: LanguageCatalog | None = None, max_bytes: int | None = None) -> None:
        self._catalog = catalog or default_catalog()
        rules = self._catalog.rules
        if max_bytes:
            rules = dataclasses.replace(rules, max_bytes=max_bytes)
        self._rules = rules

    def chunk_source(self, data: bytes, language: str) -> list[RawChunk]:
        spec = self._catalog.by_name(language)
        if spec is None:
            raise ValueError(f"unsupported language: {language}")
        tree = Parser(load_grammar(language)).parse(data)
        return _ChunkBuilder(data, spec, self._rules).build(tree.root_node)

    def chunk_files(self, files: Sequence[SourceFile]) -> Iterator[FileChunks]:
        for file in files:
            try:
                chunks = self.chunk_source(file.absolute_path.read_bytes(), file.language)
            except (OSError, ValueError, KeyError, RecursionError) as error:
                yield FileChunks(file.path, file.language, error=str(error))
                continue
            yield FileChunks(file.path, file.language, tuple(chunks))
