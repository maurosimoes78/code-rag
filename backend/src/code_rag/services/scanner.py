"""Finds the source files of a repository that the index should cover."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import pathspec

from code_rag.chunking.spec import LanguageCatalog
from code_rag.domain.models import SourceFile

DEFAULT_IGNORED_DIRS = frozenset({
    ".git", ".hg", ".svn", ".code-rag", ".idea", ".vscode", ".venv", "venv", "env",
    "node_modules", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "build", "dist", "out", "target", "vendor", "third_party",
})


@dataclass(frozen=True, slots=True)
class ScannedFile:
    source: SourceFile
    size: int
    mtime_ns: int


class RepositoryScanner:
    """Walks a directory tree, honouring the root ``.gitignore`` and skipping
    unsupported, oversized or binary files."""

    def __init__(self, catalog: LanguageCatalog, ignored_dirs: frozenset[str] = DEFAULT_IGNORED_DIRS,
                 max_file_bytes: int = 1_000_000) -> None:
        self._catalog = catalog
        self._ignored_dirs = ignored_dirs
        self._max_file_bytes = max_file_bytes

    @staticmethod
    def _gitignore(root: Path) -> pathspec.PathSpec | None:
        gitignore = root / ".gitignore"
        if not gitignore.is_file():
            return None
        return pathspec.GitIgnoreSpec.from_lines(gitignore.read_text("utf-8", errors="replace").splitlines())

    @staticmethod
    def _is_binary(path: Path) -> bool:
        with path.open("rb") as stream:
            return b"\0" in stream.read(8192)

    def scan(self, root: Path) -> list[ScannedFile]:
        root = root.resolve()
        if not root.is_dir():
            raise NotADirectoryError(f"not a directory: {root}")
        ignore = self._gitignore(root)
        found: list[ScannedFile] = []
        for directory, dirnames, filenames in os.walk(root):
            relative_dir = Path(directory).relative_to(root).as_posix()
            prefix = "" if relative_dir == "." else f"{relative_dir}/"
            dirnames[:] = sorted(
                name for name in dirnames
                if name not in self._ignored_dirs
                and not (ignore and ignore.match_file(f"{prefix}{name}/"))
            )
            for filename in sorted(filenames):
                relative = f"{prefix}{filename}"
                language = self._catalog.for_path(filename)
                if language is None or (ignore and ignore.match_file(relative)):
                    continue
                absolute = Path(directory) / filename
                try:
                    stat = absolute.stat()
                    if stat.st_size > self._max_file_bytes or self._is_binary(absolute):
                        continue
                except OSError:
                    continue
                found.append(ScannedFile(SourceFile(relative, absolute, language.name), stat.st_size, stat.st_mtime_ns))
        return found
