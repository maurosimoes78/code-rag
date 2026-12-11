"""SQLite persistence for chunk text, the file manifest and index metadata.

One database file backs three small repositories (Interface Segregation: each
service only receives the protocol it needs) and a Unit of Work that wraps an
indexing run in a single transaction.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from code_rag.domain.models import Chunk
from code_rag.domain.ports import FileState

_SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    language TEXT NOT NULL,
    kind TEXT NOT NULL,
    symbol TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_path ON chunks(path);
CREATE TABLE IF NOT EXISTS files (
    path TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL,
    size INTEGER NOT NULL,
    mtime_ns INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_CHUNK_COLUMNS = "id, path, language, kind, symbol, start_line, end_line, text"


class SqliteDatabase:
    """Owns the connection; also the Unit of Work of an indexing run."""

    def __init__(self, path: Path | str) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.executescript(_SCHEMA)
        self.lock = threading.RLock()
        self._depth = 0

    @property
    def connection(self) -> sqlite3.Connection:
        return self._connection

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.lock:
            outermost = self._depth == 0
            if outermost:
                self._connection.execute("BEGIN")
            self._depth += 1
            try:
                yield
            except BaseException:
                self._depth -= 1
                if outermost:
                    self._connection.execute("ROLLBACK")
                raise
            self._depth -= 1
            if outermost:
                self._connection.execute("COMMIT")

    def clear(self) -> None:
        with self.transaction():
            for table in ("chunks", "files", "metadata"):
                self._connection.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed table names

    def close(self) -> None:
        self._connection.close()


class SqliteChunkRepository:
    def __init__(self, database: SqliteDatabase) -> None:
        self._db = database

    def ids_for_path(self, path: str) -> set[str]:
        with self._db.lock:
            rows = self._db.connection.execute("SELECT id FROM chunks WHERE path = ?", (path,))
            return {row[0] for row in rows}

    def upsert(self, chunks: Sequence[Chunk]) -> None:
        rows = [
            (c.id, c.path, c.language, c.kind, c.symbol, c.start_line, c.end_line, c.text) for c in chunks
        ]
        with self._db.transaction():
            self._db.connection.executemany(
                f"INSERT OR REPLACE INTO chunks ({_CHUNK_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows
            )

    def delete_ids(self, ids: Iterable[str]) -> None:
        with self._db.transaction():
            self._db.connection.executemany("DELETE FROM chunks WHERE id = ?", [(i,) for i in ids])

    def get_many(self, ids: Sequence[str]) -> dict[str, Chunk]:
        result: dict[str, Chunk] = {}
        with self._db.lock:
            for start in range(0, len(ids), 500):
                batch = list(ids[start : start + 500])
                placeholders = ",".join("?" * len(batch))
                rows = self._db.connection.execute(
                    f"SELECT {_CHUNK_COLUMNS} FROM chunks WHERE id IN ({placeholders})",  # noqa: S608
                    batch,
                )
                for row in rows:
                    result[row[0]] = Chunk(*row)
        return result

    def count(self) -> int:
        with self._db.lock:
            return int(self._db.connection.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])

    def languages(self) -> dict[str, int]:
        with self._db.lock:
            rows = self._db.connection.execute(
                "SELECT language, COUNT(*) FROM chunks GROUP BY language ORDER BY language"
            )
            return {language: int(count) for language, count in rows}


class SqliteFileManifest:
    def __init__(self, database: SqliteDatabase) -> None:
        self._db = database

    def get(self, path: str) -> FileState | None:
        with self._db.lock:
            row = self._db.connection.execute(
                "SELECT sha256, size, mtime_ns FROM files WHERE path = ?", (path,)
            ).fetchone()
        return FileState(*row) if row else None

    def put(self, path: str, state: FileState) -> None:
        with self._db.transaction():
            self._db.connection.execute(
                "INSERT OR REPLACE INTO files (path, sha256, size, mtime_ns) VALUES (?, ?, ?, ?)",
                (path, state.sha256, state.size, state.mtime_ns),
            )

    def remove(self, path: str) -> None:
        with self._db.transaction():
            self._db.connection.execute("DELETE FROM files WHERE path = ?", (path,))

    def paths(self) -> set[str]:
        with self._db.lock:
            return {row[0] for row in self._db.connection.execute("SELECT path FROM files")}


class SqliteIndexMetadata:
    def __init__(self, database: SqliteDatabase) -> None:
        self._db = database

    def get(self, key: str) -> str | None:
        with self._db.lock:
            row = self._db.connection.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set(self, key: str, value: str) -> None:
        with self._db.transaction():
            self._db.connection.execute(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)", (key, value)
            )
